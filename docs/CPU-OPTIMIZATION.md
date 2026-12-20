# 面向 GPU 工作负载的 CPU 性能优化指南

[English](CPU-OPTIMIZATION.en.md) · [文档索引](README.md)

先找出 GPU 在等什么，再选择 CPU 调整项。用同一工作负载的吞吐、尾延迟和稳定性决定是否保留改动。本文适用于 Linux GPU 服务器。

[拓扑](#map) · [分析](#trace) · [训练](#train) · [推理](#serve) · [通信](#comm) · [Linux](#linux) · [BIOS](#bios) · [PCT](#pct) · [验收](#test)

| 现象 | 第一个实验 | 判读 |
|---|---|---|
| 每步开始 GPU 空闲 | 重放内存中的批次 | 空隙缩短，查存储、解码和预取 |
| GPU 间歇等待，总 CPU 占用低 | 按线程采样 | 单个调度线程可能占满一核 |
| 多卡扩展差 | 对齐各进程进入集合通信的时刻 | 最晚到达的进程可能拖慢全组 |
| 容器比宿主慢 | 对比 CPU 集合和限额 | 核数充足时仍可能被限流 |
| 只有个别节点慢 | 对比生效配置、频率、功耗与拓扑 | 逐项复验差异 |

```text
CPU   [prepare n] [submit n] [prepare n+1 ........] [submit n+1]
GPU               [copy n][compute n] [idle ......] [copy n+1]
```

只有落在关键路径上的等待才影响完成时间。若计算已覆盖下一批准备时间，继续增加加载线程可能只会挤占通信资源。

<a id="map"></a>
## 1. 在作业环境中核对拓扑

检查命令在 Linux 作业环境中用 Bash 执行。示例使用 NVIDIA GPU。启动训练或服务前，请分配独立测试资源，替换程序路径，并按本机版本核对参数。用 UUID 或 PCI 地址关联宿主机和容器。记录每个本地进程的 GPU、网卡、NUMA 节点和允许使用的 CPU。

```bash
lscpu -e=CPU,CORE,SOCKET,NODE
numactl --hardware
nvidia-smi --query-gpu=index,uuid,pci.bus_id,name --format=csv
nvidia-smi topo -m
grep -E '^(Cpus|Mems)_allowed_list' /proc/self/status
for f in /sys/class/infiniband/*/device/numa_node; do
    if test -r "$f"; then echo "$f $(cat "$f")"; fi
done
```

按 socket 和 core 的组合统计物理核。检查 `thread_siblings_list` 识别同核线程。网卡节点值 -1 表示未知。`SYS` 路径跨 NUMA 互连，`PIX` 路径至多经过一个 PCIe 桥。GPU 之间的 NVLink 路径不能说明网卡位置。

```text
Example HGX
socket 0   NUMA 0   GPU 0–3   local NICs
socket 1   NUMA 1   GPU 4–7   local NICs
```

每插槽 64 个物理核，预留 8 核给系统和共享服务，剩余 56 核供 4 个进程分配，每个最多 14 核，包含数据加载和通信线程。单路八卡按同一算法得到 7 核。用作业实际配额重算。

[Grace 平台][grace] 的 GB200、GB300 计算托盘通过 NVLink-C2C 连接 CPU 和 GPU。NUMA 列表可能包含无 CPU 的显存节点。先按 CPU 列表定位 Grace，再按 GPU 拓扑选邻近处理器。

[grace]: https://docs.nvidia.com/dccpu/grace-perf-tuning-guide/system.html

<a id="trace"></a>
## 2. 找到等待发生的位置

用 `nvidia-smi` 获取工作进程 PID，在同一 PID 命名空间采样。将 12345 换成目标 PID。

```bash
pid=12345
taskset -apc "$pid"
ps -L -p "$pid" -o tid,psr,pcpu,comm
numastat -p "$pid"
pidstat -t -u -w -p "$pid" 1 10
perf stat -e task-clock,context-switches,cpu-migrations -p "$pid" -- sleep 10
```

`PSR` 代表最近执行的 CPU。对比每个线程允许的 CPU 列表和实际执行位置。迁移频繁时先缩小同 NUMA 域内的范围。`numastat` 显示页面分布，访问代价需要另测。

在 cgroup v2 作业内，按挂载位置确认路径。比较负载前后两次计数。

```bash
cg=/sys/fs/cgroup$(awk -F: '$1=="0"{print $3}' "/proc/$pid/cgroup")
for f in cpu.max cpu.stat cpuset.cpus.effective cpuset.mems.effective; do
    if test -r "$cg/$f"; then echo "$f"; cat "$cg/$f"; fi
done
```

`cpu.max` 为 `400000 100000` 时，整个组平均可用四核时间。若 `nr_throttled` 持续增长，查上级限额和并发线程。Docker、Enroot/Pyxis 和 Kubernetes 分别核对容器参数、作业分配和 Pod 限额，进入容器复验。

对可重复的小任务用 Nsight Systems 采集稳定阶段。将 `python train.py` 替换为实际入口。

```bash
nsys profile --trace=cuda,nvtx,osrt --sample=none -o "trace-$$" python train.py
```

沿空隙回看 CPU 提交、数据复制和同步。若内核已排队，先查流依赖。[NVIDIA 的 llama.cpp 案例][ns] 区分了每个 token 之间的采样、建图开销与内核启动间隙。正式计时关闭分析器。

[ns]: https://developer.nvidia.com/blog/optimizing-llama-cpp-ai-inference-with-cuda-graphs/

<a id="train"></a>
## 3. 训练时先拆开数据准备和计算

固定张量形状、精度和批量，分三组进行短时测试。保留相同的前向、反向和集合通信。预热后比较每秒样本数、每步耗时中位数和最慢进程的 P95。

1. 重复使用显存中的批次，测量计算和通信的参考速度。
2. 改用主存中的预处理批次。若速度下降，检查主机到设备复制、内存位置和同步点。
3. 恢复真实数据。若此时才变慢，分别检查存储、分词、图像解码和增强。

**PyTorch DDP。** 为所有 rank 设置相同的 `num_workers`，从 0、2、4 逐档试验。八个 rank 各用四个 worker 就有 32 个加载进程。再分别测试 `pin_memory=True` 和 `.to(device, non_blocking=True)`，在时间线上确认复制与计算是否重叠。多进程加载时再调 `prefetch_factor`。八个 rank、四个 worker、预取系数二，最多预取 64 个批次，注意主存及 `/dev/shm` 用量。

```bash
torchrun --help | grep -i numa
OMP_NUM_THREADS=1 torchrun --standalone --nproc-per-node=8 train.py
OMP_NUM_THREADS=1 torchrun --standalone --nproc-per-node=8 --numa-binding=node train.py
```

示例要求八卡和支持该参数的 PyTorch。`train.py` 需按 `LOCAL_RANK` 选择可见设备。比较两次启动的实际亲和性，确认数据顺序和全局批量一致。`OMP_NUM_THREADS=1` 是控制线程竞争的起点。

**Megatron / NeMo。** 固定 TP、PP、DP、微批量和梯度累积，使用相同序列长度比较模拟数据和真实数据。借助 PyTorch Profiler 标记取批次、前向、反向和通信。单独记录保存检查点、验证以及流水线填充阶段。多模态任务还要固定图像分辨率和视频帧数。

参考 [PyTorch 数据加载实验](https://docs.pytorch.org/tutorials/intermediate/intermediate_data_loading_tutorial.html) 和 [torchrun NUMA 绑定](https://docs.pytorch.org/docs/stable/distributed/elastic/numa.html)。

<a id="serve"></a>
## 4. 推理时分开看首个 token 延迟和生成速度

固定请求到达率、并发上限、输入输出长度分布和缓存命中率。首个 token 延迟（TTFT）升高时，分解排队、分词、调度和预填充耗时。后续每个 token 耗时（TPOT）波动时，检查调度线程、采样和 GPU 提交间隙。另报总吞吐和达到延迟目标的有效吞吐。

| 框架 | 可复现的对照 |
|---|---|
| [vLLM](https://docs.vllm.ai/en/stable/configuration/optimization/) | 为 EngineCore 和 API 进程留出物理核。固定并行度，比较默认绑定、显式 NUMA 绑定和[优先核绑定](#pct)。记录实际策略。 |
| [SGLang](https://docs.sglang.io/docs/get-started/quickstart) | 固定调度器和模型参数，对比原始文本与等价的预分词请求。检查 tokenizer 队列和调度线程占用。 |
| [TensorRT-LLM / Triton](https://docs.nvidia.com/deeplearning/triton-inference-server/user-guide/docs/tensorrtllm_backend/README.html) | 对比核心模型与完整服务链，核对批处理、排队和前后处理耗时。 |

<a id="comm"></a>
## 5. 多卡通信先排除慢进程

用已构建的 nccl-tests 做单机八卡对照。将程序路径和消息大小换成实际值。先看初始化日志，再关闭日志计时。

```bash
NCCL_DEBUG=INFO NCCL_DEBUG_SUBSYS=INIT,GRAPH,NET \
  ./build/all_reduce_perf -b 8M -e 256M -f 2 -g 8
./build/all_reduce_perf -b 8M -e 256M -f 2 -g 8
```

记录各消息长度的 `algbw`、`busbw` 和校验错误。单机正常后，用支持 MPI 的构建，在已分配的两节点上各启动八个 rank，每个 `-g 1`。检查日志中的网卡、传输方式和 GPUDirect RDMA 实际使用情况。单机 NVLink 成绩无法验证跨机链路。MoE 还需按真实消息大小测 AllToAll。

- Slurm 作业用 `srun --cpu-bind=verbose` 配合实际程序输出绑定。Open MPI 用 `mpirun --report-bindings`。保持一个主导分配策略，检查子线程最终掩码。
- [NCCL](https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/troubleshooting/performance_and_tuning.html) 默认取继承的 CPU 集合与 GPU 邻近 CPU 的交集。交集为空时保留继承集合。仅在发现冲突后，单次测试 `NCCL_IGNORE_CPU_AFFINITY=1`，随后恢复原环境。
- 若通信测试稳定而训练卡顿，检查各 rank 等待数据、进入集合通信的时差和计算重叠。先解决最晚到达的 rank。

<a id="linux"></a>
## 6. 用短实验选择 Linux 策略

```bash
mpstat -P ALL 1 5
cpupower frequency-info
grep -H . /sys/devices/system/cpu/cpufreq/policy0/{scaling_driver,scaling_governor,energy_performance_preference}
turbostat --quiet --interval 1 --num_iterations 5
grep -Ei 'mlx5|nvidia' /proc/interrupts
```

在负载中采样。`policy0` 仅代表一组 CPU，逐组核实。驱动可能省略部分文件。`turbostat` 需要平台支持和相应权限。对比忙时频率、空闲驻留、封装功耗和温度。频率随持续负载下降时先查散热和功率上限。

- P-state 管理运行性能，C-state 管理空闲深度。先区分 `intel_pstate`、`amd_pstate` 和其他驱动。EPP、EPB 是偏好提示。分别测试频率策略和空闲唤醒延迟，记录功耗。恢复原驱动策略和偏好。
- 用 `taskset -c 2-5 ./app` 试验允许的本地核心。再用 `numactl --physcpubind=2-5 --preferred=0 ./app` 测内存位置。替换示例编号，绑定后再初始化缓冲区，保持首次写入线程一致。
- 对比两次中断计数，检查热点 IRQ 与关键线程是否同核。先移动应用线程，核实 irqbalance 策略后再考虑专用核心。仅在页表开销显著时对照大页策略，同时观察内存碎片整理引起的尾延迟。大页与锁页内存用途不同。

<a id="bios"></a>
## 7. 硬件选型和 BIOS 决策

串行调度受限时比较持续单核性能，解码并发高时比较可分配物理核和缓存。CPU 卸载还要实测内存带宽、通道填充、PCIe 链路宽度及插槽位置。用同一 GPU、数据和软件栈试跑。SPEC CPU 成绩可用于查找候选设置，GPU 业务收益另测。

| 选项 | 试验与代价 |
|---|---|
| Intel SNC、AMD NPS | 每插槽一个 NUMA 域可从关闭 SNC 或 NPS1 且关闭 L3 Cache as NUMA Domain 起步。多实例可对照更细分域，重新绑定并比较远端访问和带宽。 |
| AMD CCD、IOD、Data Fabric | 比较共享同一 CCD 缓存与分散放置的线程。结合 I/O 芯片和网卡位置检查跨域流量。CPPC 与 Preferred Cores 影响性能请求和调度偏好。 |
| Turbo、Core Performance Boost、确定性模式 | 同时检查功率与持续频率。AMD 平台可比较性能确定性与功率确定性下的节点间离散度。 |
| HT / SMT | 固定物理核心，先用每核一个线程，再加入兄弟线程。观察缓存竞争和吞吐。 |
| EPB、延迟优化、预取与缓存 | 确认由 BIOS 还是 OS 控制。逐项测 KTI Prefetch、LLC Dead Line Alloc、Stale AtoS 对带宽、缓存缺失和应用延迟的影响。 |
| VMX / SVM | 依据虚拟化需求保留。关闭前核对虚拟机依赖。 |

保存原值，在维护窗口单项修改。重启后分别核对 BIOS 生效值、操作系统拓扑和应用性能。暂存与生效不一致时，记录固件版本、任务和差异，暂停性能归因。回退后重复三项核对。参考 [AMD EPYC 9005 指南](https://docs.amd.com/api/khub/documents/HqJLF4VcKZh3WwXP1kNbLA/content)。

<a id="pct"></a>
## 8. Intel Priority Core Turbo

下表按 Intel 官方产品规格整理。新型号查 Intel ARK 的 Max PCT cores 和 Max PCT core frequency。[6767P](https://www.intel.com/content/www/us/en/products/sku/241845/intel-xeon-6767p-processor-336m-cache-2-40-ghz/specifications.html) 与 6776P 都有 64 核，只有后者的规格页列出 PCT 核数和频率。

| Xeon | 核/插槽 | 插槽上限 | PCT 核/插槽上限 | PCT 峰值 |
|---|---:|---:|---:|---:|
| [6962P](https://www.intel.com/content/www/us/en/products/sku/244339/intel-xeon-6962p-processor-432m-cache-2-70-ghz/specifications.html) | 72 | 2 | 8 | 4.4 GHz |
| [6776P](https://www.intel.com/content/www/us/en/products/sku/243691/intel-xeon-6776p-processor-336m-cache-2-30-ghz/specifications.html) | 64 | 2 | 8 | 4.6 GHz |
| [6774P](https://www.intel.com/content/www/us/en/products/sku/243692/intel-xeon-6774p-processor-336m-cache-2-50-ghz/specifications.html) | 64 | 1 | 8 | 4.6 GHz |

[英特尔技术说明][intel]描述了如何通过 SST-TF 调整睿频分配，借助 SST-CP 的服务等级（CLOS）指定优先核心。功率有限时，普通核心可能降频。若加载和通信也依赖这些核，必须测整条业务链。SST-PP 定义性能配置档，SST-BF 管理基础频率分配，两者均不能单独证明 PCT 已开启。

### 开启与识别

1. 在支持该选项的 Supermicro BIOS 里查找 `Advanced → CPU Configuration → Advanced Power Management Configuration → CPU P State Control → PCT Enable`。记录原值和分区数。选择 `Enabled`，保存并重启。对照组使用 `Disabled`。此路径来自现场操作记录，具体版本以实际菜单为准。找不到时核对型号和 OEM 说明，保留普通 Turbo 设置。
2. 在宿主机使用与内核匹配的 [Intel SST 工具][sst]。按授权读取各插槽的启用状态和优先级。遇到权限、驱动、固件锁定或 API 版本问题，标记为未知。运行时修改可能覆盖 BIOS 分配。

```bash
sudo intel-speed-select turbo-freq info
sudo intel-speed-select core-power info
lscpu -p=CPU,CORE,SOCKET,NODE | grep -v '^#' |
while IFS=, read -r cpu core socket node; do
    echo "socket=$socket node=$node core=$core cpu=$cpu"
    sudo -n intel-speed-select --cpu "$cpu" core-power get-assoc || break
done
sudo intel-speed-select --cpu 0 core-power get-config -c 0
```

3. 查询实际关联的 CLOS，替换最后一行的 CPU 和等级编号，逐个核对频率上限。结合 SST-TF 启用状态判断。按插槽和物理核合并兄弟线程。负载下用忙时频率复核。单次超过 4 GHz 或界面显示最多 8 核均不足以确认。

### 八卡推理示例

以 [NVIDIA 的双路 6776P 布局][nv]为例，每插槽四个分区，每区两个优先核。下例假设可见 GPU 前四张在节点 0，后四张在节点 1，每个 worker 选两个物理核。先设置本地模型路径 `MODEL`。核对本机 `vllm serve --help=all`，严格内存绑定要求每个节点有足够主存，CPU 卸载尤其要注意。

```bash
vllm serve "${MODEL:?set MODEL}" --tensor-parallel-size 8 \
  --numa-bind --numa-bind-nodes 0 0 0 0 1 1 1 1 \
  --numa-bind-cpus 0-1 16-17 32-33 48-49 64-65 80-81 96-97 112-113
```

启动后逐进程复查允许列表。虚拟机从宿主机核对 vCPU 映射。若 EngineCore 或数据线程排队，先扩大本地核心集合再测。

[intel]: https://cdrdv2-public.intel.com/846906/846906_PCT_Technology_Technical_Article_Rev_1_5_1.pdf
[sst]: https://www.kernel.org/doc/html/next/admin-guide/pm/intel-speed-select.html
[nv]: https://docs.nvidia.com/ai-enterprise/planning-resource/optimizing-vm-configuration-ai-inference-blackwell-ultra-hgx/configuring-virtual-machines/

<a id="test"></a>
## 9. 如何决定保留哪项改动

先约定业务目标和可接受的功耗、错误率与 P99 延迟。固定节点、固件、GPU 功率上限、容器、模型、并行度、输入、并发、内存策略和缓存状态。每组预热至频率和吞吐稳定，交替运行 A/B 与 B/A，建议至少五对。保留每次结果。端到端计时需等待设备工作完成。

| 组别 | PCT | CPU 分配 | 对照问题 |
|---|---|---|---|
| A | 关 | 默认 | 基准 |
| B | 开 | 默认 | 默认调度下开关的整体影响 |
| C | 关 | D 的同一组物理核 | 相对 A，固定位置的影响 |
| D | 开 | 优先核 | 相对 C，固定位置下的开关影响 |
| E | 开 | 同一 NUMA 域等量普通核 | 相对 D，不同核组的差异 |

先在开启状态记录核心映射。若框架自动调整绑定，核查实际线程掩码，必要时显式固定。C 和 D 的内存、兄弟线程和服务进程位置均须一致。用同样方法单独改变每 GPU 核数、SMT、频率策略或预取深度。

**记录模板**

| 组/轮 | 活动配置与 CPU 列表 | 请求或样本数 | 吞吐 | P50/P95/P99 延迟 | 达标吞吐 | 功耗/错误 | 结论 |
|---|---|---:|---:|---|---:|---|---|
| A/1 | | | | | | | |

按每对计算吞吐变化 `(B/A−1)×100%` 和延迟降幅 `(1−B/A)×100%`，汇总中位数和范围。若方向反复或变化小于基线波动，记录为未分辨出收益。回退后重跑基准，检查环境漂移。

### 公开结果的适用范围

- [AMD](https://www.amd.com/en/products/processors/server/epyc/ai/9004-host-cpu-gpu.html) 使用定制双路 EPYC 9554 和八张 H100。CPU 从 2 提至 3 GHz 时，Llama 2 7B 微调平均耗时由 649.38 秒降至 507.10 秒。等工作量换算吞吐提升约 28%。这是概念验证。
- [Supermicro 与 Intel](https://www.supermicro.com/products/brief/product-brief-Supermicro-Intel-PCT-Benefits.pdf) 的八卡 B300、Qwen3-235B、100K 上下文测试报告了 121 和 218 tokens/s 的达标吞吐。比较涉及不同处理器方案和亲和性。延迟门槛会放大达标请求数的变化。
- [vLLM PR 43270](https://github.com/vllm-project/vllm/pull/43270) 在已开启 PCT 的 DGX B300 上同时调整 worker 和 EngineCore 亲和性，报告总吞吐提高 64.4%。该实验无法单独量化 PCT 开关的收益。
