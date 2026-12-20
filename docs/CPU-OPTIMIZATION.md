# GPU 服务器的 BIOS 与 Linux CPU 调优

[English](CPU-OPTIMIZATION.en.md) · [文档索引](README.md)

同一批八卡服务器只有几台慢，先比较**负责提交 GPU 工作的线程在哪个物理核上运行、忙时频率是多少、数据从哪个插槽来**。把慢节点和正常节点放在同一负载阶段对照。整机平均频率会掩盖单个慢核，空载频率也不能代表带载能力。

[BIOS](#bios) · [Linux 策略](#policy) · [带载判读](#load) · [绑核与内存](#map) · [Intel PCT](#pct) · [对照实验](#test)

<a id="bios"></a>
## 1. BIOS 里优先改什么

先保存生效值和固件版本。每次只改变一个可独立控制的选项。切换整机性能模板时，把模板联动改变的值一起导出。维护窗口内按厂商要求重启，重新读取生效值。暂存值正确、生效值未变时，这轮实验无效。

### 频率上不去，先查控制权和功耗

| 现场问题 | 固件侧对照 | 判断依据 |
|---|---|---|
| Intel 调了 EPB 没变化 | `Power Performance Tuning` 选择 `OS Controls EPB` 后核对 HWP 与 EPP。保留 SpeedStep 和 Hardware P-States 原值做第一轮 | 操作系统获得偏好选择权。硬件仍在功耗、温度和频率边界内选频。HWP 可用 EPP 时优先查 EPP。 |
| 热点核始终低于预期 | 检查 Intel Turbo Boost 或 AMD Core Performance Boost，再核对 Linux 的 boost 限制 | 比较同一物理核在少核、全核和 CPU/GPU 联合负载下的忙时频率。单核峰值不能作为全核验收线。 |
| 间歇负载尾延迟高 | 单测 Latency Optimized Mode，再单测封装或核心 C-state 限制。AMD 分开测 Global C-state Control 和 Data Fabric C-states | 空闲退出可能拖慢下一次提交。只在深度驻留和唤醒延迟同时下降、业务 P99 改善时保留，记录空闲功耗。 |
| 同型号 EPYC 节点间差异大 | 若支持，允许手动选择 Determinism Slider。固定功率上限，比较 Performance 和 Power | 前者重视同型号性能一致性，后者允许各颗 CPU 利用功率预算发挥性能。比较最慢节点、节点间离散度和总吞吐。 |

SMC SYS-822GS-NB3RT 的 BIOS 2.0 样本把 Latency Optimized Mode 的 Auto 映射为 Enable。该版本从 Auto 改为 Enabled 可能没有实际变化。先核对本机选项说明。

### 远端访问和缓存竞争

先固定 GPU、CPU 和内存位置。若把缓冲区移回本地就能恢复性能，优先修正分配策略。确实存在跨插槽共享时，再单独测试以下选项。

| 选项 | 机制和实验 |
|---|---|
| KTI Prefetch | 提前发起跨 UPI 的远端内存读取。远端延迟高时试开。比较远端读延迟、链路流量和提交间隔，注意多余读取占用带宽。 |
| Stale AtoS | 在特定读取和一致性探测结果下把目录状态从 A 转为 S。分别测多核共享读和读写交替。后一种场景还要考虑后续写入取得独占权限的成本。 |
| LLC Dead Line Alloc | 控制被判定为低复用的缓存行是否有机会进入末级缓存。流式数据挤占热点数据时试关。若重复访问增加内存读取，恢复原值。 |
| Hardware Prefetcher | 针对可预测访问流提前取数。顺序扫描与随机访问分开测试，结合内存带宽和每单位工作量的缓存缺失判读。 |

机制参考 [Intel 平台选项说明](https://spec.org/cpu2026/flags/Intel-Platform-Settings-EMR-v2.2026-08-11.html) 和 [AMD EPYC 9005 调优指南](https://docs.amd.com/api/khub/documents/HqJLF4VcKZh3WwXP1kNbLA/content)。不同代际的 Auto 策略按固件核实。SPEC CPU 成绩仅用于筛选值得验证的设置。

<a id="policy"></a>
## 2. BIOS 已交给 OS，Linux 到底在执行什么策略

以下 Bash 示例把 `cpu` 换成目标线程所在的逻辑 CPU。多插槽或多策略组逐组检查。缺少接口时保留未知状态。

```bash
cpu=0
root=/sys/devices/system/cpu
p=$root/cpu$cpu/cpufreq
readlink -f "$p"
for f in "$root"/{intel_pstate,amd_pstate}/status \
         "$root"/intel_pstate/{no_turbo,max_perf_pct} "$root"/cpufreq/boost \
         "$root/cpu$cpu/power/energy_perf_bias" \
         "$p"/{affected_cpus,scaling_driver,scaling_governor,scaling_min_freq,scaling_max_freq,cpuinfo_max_freq,boost,energy_performance_preference,energy_performance_available_preferences}; do
    if test -r "$f"; then echo "$f = $(cat "$f")"; fi
done
```

- **Intel active + HWP** 使用 `performance` 时驱动优先将 EPP 设为 0，缺少 EPP 时使用 EPB。此时反复写 EPB 通常没有收益。`no_turbo=1` 禁止睿频。对照 `scaling_max_freq`（kHz）和 `max_perf_pct`，先找上限。
- **AMD active** 由硬件在约束内依据 EPP 选频。**guided** 由 OS 提供范围，硬件在范围内选择。**passive** 由调速器提出性能请求。Preferred Cores 影响调度偏好，显式绑核会限制可选范围。

### 单独测一次 EPP

只在独占测试机上以有权限的 Bash 运行。先确认 `affected_cpus`，排除其他电源管理服务的覆盖。保持调速器不变，先用原策略测一次。下面在当前策略组把 EPP 临时改成 `performance`，在另一个终端重复负载，按回车恢复。驱动拒绝、已处于目标值或不提供该接口时跳过。若原值是自定义数值，先确认驱动支持原值回写。

```bash
(
    set -eu
    f=${p:?run the policy check first}/energy_performance_preference
    test -w "$f"
    old=$(cat "$f")
    echo "Original EPP: $old"
    test "$old" != performance || exit 0
    grep -qw performance "$p/energy_performance_available_preferences"
    restore_epp() {
        echo "$old" > "$f" && test "$(cat "$f")" = "$old" ||
            echo "Check EPP restoration: $f" >&2
    }
    trap restore_epp EXIT
    trap 'exit 1' INT TERM HUP
    echo performance > "$f"
    cat "$f"
    read -r -p 'Press Enter after the run to restore EPP'
)
```

测试期间和结束后重新读取该文件。若策略被系统服务改回，先确认管理策略归属。驱动细节见 [Intel](https://docs.kernel.org/admin-guide/pm/intel_pstate.html) 和 [AMD](https://docs.kernel.org/admin-guide/pm/amd-pstate.html)。

<a id="load"></a>
## 3. performance 下频率仍然低

选择稳定负载窗口，保留逐核行和插槽汇总。以下计数器依赖硬件与权限，热节流计数在测试前后各读一次。

```bash
grep -H . /sys/devices/system/cpu/cpu*/thermal_throttle/*throttle_count 2>/dev/null
sudo turbostat --quiet --interval 1 --num_iterations 10
```

以下为判读示例，数值仅作演示。

```text
CPU    Busy%    Avg_MHz    Bzy_MHz
 16     25.0       1000       4000
 17    100.0       2300       2300
```

- CPU 16 忙时已达 4 GHz。平均 1 GHz 来自占空比。检查线程在等数据、同步还是等调度。
- CPU 17 一直忙。先查策略上限和 PCT 分类。把同一线程移到同插槽空闲物理核，固定内存位置。若频率随核心变化，查优先级和同核竞争。
- 若整个插槽降频，对齐 `PkgWatt`、`PkgTmp` 与限频计数。热节流计数增加支持温度限制的判断。功耗贴近上限时还需平台限功率事件佐证。只在 GPU 联合负载下降时，检查整机功率预算和风道。

<a id="map"></a>
## 4. 给 GPU 分配物理核和内存

每插槽一个 NUMA 域的起点是 Intel 关闭 SNC，AMD 选 NPS1 并关闭 L3 Cache as NUMA Domain。保持跨插槽内存交织关闭。重启后检查实际拓扑。EPYC 上一个 NUMA 域可能包含多个 CCD，同域内仍需比较共享 L3 和跨 CCD 分布。多实例尝试更细分域时，必须重新定位 GPU、网卡和内存。

```bash
pid=12345
lscpu -e=CPU,CORE,SOCKET,NODE
nvidia-smi topo -m
taskset -apc "$pid"
ps -L -p "$pid" -o tid,psr,pcpu,comm
grep -E '^(Cpus|Mems)_allowed_list' "/proc/$pid/status"
numastat -p "$pid"
```

将 PID 换成实际进程。`PSR` 是上一次运行位置。逐线程核对允许列表。`numastat` 显示页面驻留，远端访问频率还需硬件计数器验证。

**双路八卡示例。** 每插槽 64 个物理核、4 张本地 GPU。先预留 8 核给系统和共享服务，每卡最多分 14 核。按实际作业配额重算，分别试每卡 4、8、14 核。记录最慢卡对应线程的调度等待和整机吞吐。SMT 兄弟线程共享执行资源，先每核选一个逻辑 CPU，再比较加入兄弟线程的结果。

假设 CPU 2–5 是节点 0 的四个独立物理核，目标 GPU 也在节点 0。以相同输入分别启动三次应用，每次只改一个因素。

```bash
./app
taskset -c 2-5 ./app
numactl --physcpubind=2-5 --preferred=0 ./app
```

在分配缓冲区前完成绑定。第三组允许本地内存不足时回退。若页面原已在本地，第二、三组接近符合预期。若关键核抖动，比较两次 `/proc/interrupts`，先让关键线程避开繁忙网卡中断，再评估 IRQ 调整。

<a id="pct"></a>
## 5. Intel Priority Core Turbo

下表按 Intel 官方产品规格整理。新型号查 Intel ARK 的 Max PCT cores 和 Max PCT core frequency。[6767P](https://www.intel.com/content/www/us/en/products/sku/241845/intel-xeon-6767p-processor-336m-cache-2-40-ghz/specifications.html) 与 6776P 都有 64 核，只有后者的规格页列出 PCT 核数和频率。

| Xeon | 核/插槽 | 插槽上限 | PCT 核/插槽上限 | PCT 峰值 |
|---|---:|---:|---:|---:|
| [6962P](https://www.intel.com/content/www/us/en/products/sku/244339/intel-xeon-6962p-processor-432m-cache-2-70-ghz/specifications.html) | 72 | 2 | 8 | 4.4 GHz |
| [6776P](https://www.intel.com/content/www/us/en/products/sku/243691/intel-xeon-6776p-processor-336m-cache-2-30-ghz/specifications.html) | 64 | 2 | 8 | 4.6 GHz |
| [6774P](https://www.intel.com/content/www/us/en/products/sku/243692/intel-xeon-6774p-processor-336m-cache-2-50-ghz/specifications.html) | 64 | 1 | 8 | 4.6 GHz |

### 一颗核能跑多快，先看两张表

**SST-TF（Turbo Frequency）决定睿频上限。** 高优先级表按核心数量分档，再按指令类型给出频率上限。普通核另有频率限制（clip）。查表时要看关键线程所在的那一档。实际运行频率还受封装功耗和温度约束。

**SST-CP（Core Power）决定物理核归属。** 最多四个服务等级（CLOS 0–3），各有频率上下限。顺序模式下 CLOS 0 优先，比例模式按权重分配。一个物理核的两个 SMT 线程共用等级。线程迁移到另一颗核，就受目标核的策略约束。[Linux SST 指南][sst]

**PCT（Priority Core Turbo）在特定型号上组合使用这两项机制。** 假设第一档支持 8 个优先核，增加第 9 个可能让整组落入下一档，原先 8 个核的睿频上限也会下降。双路八卡服务器若每路直连四张卡，每卡一个关键线程，先在每路各选四个本地物理核。再看普通核上的通信线程是否因限频拖慢整机。[Intel PCT 技术说明，第 11–13 页][intel]

### 开启与识别

1. 在支持该选项的 Supermicro BIOS 里查找 `Advanced → CPU Configuration → Advanced Power Management Configuration → CPU P State Control → PCT Enable`。记录原值和分区数。选择 `Enabled`，保存并重启。对照组使用 `Disabled`。此路径来自现场操作记录，具体版本以实际菜单为准。找不到时核对型号和 OEM 说明，保留普通 Turbo 设置。
2. 在宿主机使用与内核匹配的 [Intel SST 工具][sst]。按授权读取各插槽的启用状态和优先级。遇到权限、驱动、固件锁定或 API 版本问题，标记为未知。运行时修改可能覆盖 BIOS 分配。

```bash
sudo intel-speed-select perf-profile get-config-current-level
sudo intel-speed-select perf-profile info
sudo intel-speed-select turbo-freq info -l 0
sudo intel-speed-select --cpu 0 core-power info
sudo -v
lscpu -b -p=CPU,CORE,SOCKET,NODE | grep -v '^#' |
while IFS=, read -r cpu core socket node; do
    echo "CPU=$cpu core=$core socket=$socket NUMA=$node"
    sudo -n intel-speed-select --cpu "$cpu" core-power get-assoc </dev/null || exit 1
done
sudo intel-speed-select --cpu 16 core-power get-config -c 0
sudo intel-speed-select --cpu 18 core-power get-config -c 3
```

3. 按以下顺序判读。命令中的档位、CPU 和等级编号都要换成本机的值。

- **当前档位**。按各域实际启用的 SST-PP 档位替换 `-l 0`。查看该档的 `speed-select-turbo-freq`。`disabled` 表示支持但未开启，`unsupported` 表示该档不支持。SST-BF 管理基础频率分配，另行查看。
- **等级是否生效**。每个封装或独立控制的 die 选一颗 CPU 执行 `core-power info`，核对 `clos-enable-status` 和 `priority-type`。TF 或等级控制关闭时，即使查到 CLOS 0 也无法确认 PCT 生效。
- **线程用到了哪颗核**。从 `get-assoc` 中选同一路、不同等级的两颗核，分别替换 `--cpu` 和 `-c`。例如 [Intel 自定义配置，第 12 页][intel] 将 CLOS 0 设为 4600–4600 MHz、CLOS 3 设为 800–2500 MHz。这是示例配置范围。用 `taskset -pc "$tid"` 查关键线程允许使用的 CPU。若跨等级，分别固定在两颗本地核上运行同一负载，对照忙时频率 `Bzy_MHz` 和整机吞吐。

### 如何分配优先核

[NVIDIA 的双路 6776P 示例][nv]中，首个插槽的优先核对应逻辑 CPU 0、1、16、17、32、33、48、49 及其兄弟线程。四张本地 GPU 可各分两个优先核给关键提交线程。把后台线程放在其他物理核，观察普通核是否拖慢数据准备。核号由本机映射决定。若固件锁定分配，保留原配置，只比较线程位置。

[intel]: https://cdrdv2-public.intel.com/846906/846906_PCT_Technology_Technical_Article_Rev_1_5_1.pdf
[sst]: https://www.kernel.org/doc/html/next/admin-guide/pm/intel-speed-select.html
[nv]: https://docs.nvidia.com/ai-enterprise/planning-resource/optimizing-vm-configuration-ai-inference-blackwell-ultra-hgx/configuring-virtual-machines/

<a id="test"></a>
## 6. 如何决定保留哪项改动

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
