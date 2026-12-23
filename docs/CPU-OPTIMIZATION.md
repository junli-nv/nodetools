# GPU 推理服务器的 BIOS 与 Linux CPU 调优

[English](CPU-OPTIMIZATION.en.md) · [文档索引](README.md)

[定位](#start) · [BIOS](#bios) · [Linux](#policy) · [NUMA](#map) · [调度](#sched) · [Uncore](#cache) · [6767P](#sst-6767p) · [PCT](#pct) · [验收](#test) · [案例](#evidence)

<a id="start"></a>
## 1. 推理瓶颈定位

### CPU 对推理性能的影响

| 优化目标 | CPU 侧影响因素 | 判断依据 |
|---|---|---|
| 降低首 Token 延迟（TTFT） | 请求调度、单核执行、唤醒和内存局部性 | 固定输入长度和到达率，分开观察排队、CPU 准备和 GPU 预填充时间 |
| 缩短相邻输出 Token 间隔（ITL） | 提交线程被抢占、迁核、忙时频率下降 | 对齐提交延迟与 GPU 空档，排除通信等待和输出缓冲 |
| 提高并发吞吐 | 可用物理核、CPU 时间配额、内存带宽 | 固定 GPU 配置，增加本地物理核后比较达标请求率 |
| 降低尾延迟 | IRQ、SMT 竞争、深度空闲退出、周期性限流 | 分别统计 TTFT 和 ITL 的 P99，核对尖峰是否与干扰同步 |

[指标定义][metrics]。TTFT 包含网络和排队时间。按请求计算的平均每输出 Token 时间（TPOT）会掩盖个别停顿，流式验收需保留 ITL 分布。

[metrics]: https://docs.nvidia.com/nim/benchmarking/llm/latest/metrics.html

### 现场排查顺序

在首 Token 延迟、输出间隔、错误率和整机功耗均达标的条件下，选择能持续处理最多请求的配置。先记录生产基线，再按下表选择一次对照。新机部署从[第 2 节](#bios)开始，容量验收见[第 9 节](#test)。

| 现场症状 | 同一时间窗口核查 | 首轮对照 |
|---|---|---|
| 突发请求首 Token 慢 | 空闲后的首次唤醒、排队时间 | 固定到达节奏，单测深度空闲限制 |
| 生成期间间歇停顿 | GPU 工作间隙与提交线程等待是否重合 | 将该线程移至空闲本地物理核，避开同核竞争 |
| 高并发吞吐提前饱和 | CPU 配额限流、可运行线程积压 | 先解除测试组的配额瓶颈，再比较核数 |
| 单卡或跨节点慢 | GPU、网卡、CPU 与内存所属 NUMA 节点 | 固定通信路径，分别调整线程和内存位置 |

若关键线程的等待或执行时间已缩短，GPU 工作间隙和达标吞吐却无可重复的改善，保留原配置，转查 GPU 执行、通信和请求排队。

### 按推理场景选择优化方向

| 场景 | 首选对照 | 验收重点 |
|---|---|---|
| 低并发交互 | [独占物理核](#map)，再测优先核和空闲策略 | TTFT、ITL P99 和空闲功耗 |
| 高并发在线服务 | [配额和调度等待](#sched)，再测 SMT 与核数 | 延迟达标的最大持续请求率 |
| 长上下文 | [本地内存](#map)，再测 Uncore | 相同输入长度和缓存命中率下的 TTFT |
| 多实例共机 | 分离物理核及兄弟线程，再查[缓存竞争](#cache) | 各实例 P99 和总吞吐 |
| 多节点 | 对齐 GPU、NIC 与通信线程，避开[繁忙 IRQ](#sched) | 最慢节点的等待时间和集群吞吐 |

<a id="bios"></a>
## 2. BIOS 起始配置

“SMC 默认值”取自 [SYS-822GS-NB3RT 固件选项说明](hardware/smc/hgx/sys-822gs-nb3rt/redfish-archives/)（BMC 01.12.02.03，6767P）。“—”表示未在该样本确认或不适用。Default 指本机固件默认值。以 KTI Prefetch 为例，样本生效值为 Enabled，默认值为 Auto。生产节点保留经验证配置。

本手册面向裸机。部署要求为每插槽一个 NUMA 域、关闭 CPU 虚拟化。其余项目用于建立可复测的起点。先记录现值和固件版本，核对 OEM 模板联动项，再逐项对照。

### Intel Xeon 6 推理服务器建议起始配置

| 参数 | SMC 默认值 | 建议起点 | 目的或调整条件 |
|---|---|---|---|
| Workload Profile | Disabled | Disabled | 手动调优前解除模板覆盖 |
| Turbo Mode | Enabled | Enabled | 保留睿频 |
| SpeedStep | Enabled | Enabled | 保留动态选频 |
| Hardware P-States | Native Mode | Native Mode | 启用 HWP，核对驱动 |
| Power Performance Tuning | OS Controls EPB | OS Controls EPB | 由系统管理性能偏好 |
| Linux EPP | — | performance | 第 3 节单测，属于 OS 策略 |
| Latency Optimized Mode | Auto | Enabled | 先确认 Auto 的含义 |
| NUMA | Enabled | Enabled | 保留插槽边界 |
| SNC | Auto | Disabled | 每路一个域 |
| Node Interleaving | — | Disabled | 关闭跨插槽内存交织 |
| Intel Virtualization Technology | Enabled | Disabled | 裸机部署要求 |
| Hyper-Threading | — | Enabled | 对照独占物理核及关闭 SMT |
| Package C-State | Auto | Auto | 空闲后首请求慢时单测 |
| Core C-states | — | Default | 与封装限制分开测 |
| Hardware Prefetcher | Enabled | Enabled | 随机读取占用带宽时对照关闭 |
| KTI Prefetch | Auto | Auto | 远端读延迟高时测试开启 |
| LLC Dead Line Alloc | Enabled | Enabled | 流式访问挤占缓存时测试关闭 |
| Stale AtoS | Auto | Auto | 对照共享读与写入竞争 |
| Uncore Frequency | — | Default | 先测访存延迟 |
| 6767P SST-PP | Auto | Auto | 记录活动档位后对照 0 和 1 |
| 6776P PCT | — | Off / On | 同核对照，按第 8 节验收 |

### AMD EPYC

| BIOS 项目 | 起始值 | 调整依据 |
|---|---|---|
| NPS / L3 Cache as NUMA Domain / SVM | NPS1 / Disabled / Disabled | 核对每路 CPU 和内存归属 |
| Core Performance Boost / CPPC | 支持时启用 | 确认 Linux 驱动及偏好策略 |
| SMT | Enabled | 优先测试独占物理核 |
| Global / DF C-states | 默认值 | 分开评估唤醒延迟和功耗 |
| Determinism | 保留平台策略 | 对照最慢节点与整组吞吐 |

[AMD EPYC 9005 平台参考](https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/58479_amd-epyc-9005-tg-hpc.pdf)

**重启验收**。读回生效值，按第 4 节核对插槽与 NUMA 节点的对应关系。存在虚拟 NUMA 选项时关闭，单独识别无 CPU 的内存节点。关闭 VMX 或 SVM 不涉及 VT-d 或 IOMMU。仅暂存值变化的试验不计入性能比较。

### 频率、功耗与唤醒延迟

| 现场问题 | 固件侧对照 | 判断依据 |
|---|---|---|
| Intel EPB 调整后频率无变化 | `Power Performance Tuning` 选择 `OS Controls EPB` 后核对 HWP 与 EPP。保留 SpeedStep 和 Hardware P-States 原值做第一轮 | 操作系统获得偏好选择权。硬件仍在功耗、温度和频率边界内选频。HWP 可用 EPP 时优先查 EPP。 |
| 热点核始终低于预期 | 检查 Intel Turbo Boost 或 AMD Core Performance Boost，再核对 Linux 的 boost 限制 | 比较同一物理核在少核、全核和 CPU/GPU 联合负载下的忙时频率。单核峰值不能作为全核验收线。 |
| 间歇负载尾延迟高 | 单测 Latency Optimized Mode，再单测封装或核心 C-state 限制。AMD 分开测 Global C-state Control 和 Data Fabric C-states | 空闲退出可能拖慢下一次提交。以 P99 改善和空闲功耗预算决定是否保留。深度空闲状态驻留时间和唤醒延迟用于分析原因。 |
| 同型号 EPYC 节点间差异大 | 若支持，允许手动选择 Determinism Slider。固定功率上限，比较 Performance 和 Power | 前者重视同型号性能一致性，后者允许各颗 CPU 利用功率预算发挥性能。比较最慢节点、节点间离散度和总吞吐。 |

**Latency Optimized Mode** 可显式设为 Enabled，以统一节点配置。SMC SYS-822GS-NB3RT BIOS 2.0 的选项说明将 Auto 定义为启用。该版本上，Auto 与 Enabled 属于同一策略。评估收益应比较 Disabled 与 Enabled，并固定 C-state 设置。

<a id="policy"></a>
## 3. Linux 频率与空闲策略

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

### EPP 单变量对照测试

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
### performance 策略下的低频诊断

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
- CPU 17 在采样周期内持续运行。先查策略上限和 PCT 分类。把同一线程移到同插槽空闲物理核，固定内存位置。若频率随核心变化，查优先级和同核竞争。
- 若整个插槽降频，对齐 `PkgWatt`、`PkgTmp` 与限频计数。热节流计数增加支持温度限制的判断。功耗贴近上限时还需平台限功率事件佐证。只在 GPU 联合负载下降时，检查整机功率预算和风道。

### 空闲后的首请求延迟

```bash
cpu=0
d=/sys/devices/system/cpu/cpu$cpu
cat "$d/topology/thread_siblings_list"
grep -H . "$d"/cpuidle/state*/{name,latency,usage,time}
```

将 cpu 替换为关键线程所在核。对同样的突发请求，在采样前后计算 usage 和 time 的差值。[CPUIdle](https://docs.kernel.org/admin-guide/pm/cpuidle.html) 的 latency 是驱动给出的退出延迟参数。对照组只限制一个深度状态，比较每次空闲后首请求的 TTFT、后续请求和空闲功耗。持续负载也慢时，优先查调度等待。

<a id="map"></a>
## 4. GPU 本地性与 SMT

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

### SMT 对照

| 组别 | 关键线程 | 目的 |
|---|---|---|
| 开启，共享 | 允许兄弟线程工作 | 记录现网容量 |
| 开启，独占 | 保持原核，移走兄弟线程上的任务和繁忙 IRQ | 同核竞争是否影响尾延迟 |
| 关闭 | 重启后重建等量物理核映射 | 计入后台任务可用 CPU 减少的影响 |

跨插槽服务按进程角色分配。每个 GPU 工作进程使用本地核和内存，共享调度进程另留物理核。确认父进程的允许列表覆盖所有工作进程需要的节点。[NVIDIA 通信调优](https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/troubleshooting/performance_and_tuning.html)

<a id="sched"></a>
## 5. CPU 配额、调度与中断

在宿主机的标准 cgroup v2 挂载下，将 pid 和 tid 换成目标进程及关键线程编号。负载稳定后采样两次，按差值判断。

```bash
pid=12345
tid=12346
(
    set -eu
    t=/proc/$pid/task/$tid
    rel=$(awk -F: '$1=="0" {print $3}' "$t/cgroup")
    test -n "$rel"
    for sample in 1 2; do
        date +%s
        cat "$t/schedstat"
        grep -E 'Cpus_allowed_list|Mems_allowed_list' "$t/status"
        g=$(realpath -e "/sys/fs/cgroup$rel")
        while [[ $g == /sys/fs/cgroup/* ]]; do
            echo "$g"
            for f in cpu.max cpu.stat cpu.pressure cpuset.cpus.effective; do
                if test -r "$g/$f"; then grep -H . "$g/$f"; fi
            done
            g=$(dirname "$g")
        done
        grep -E 'CPU0|mlx5|nvme' /proc/interrupts
        if test "$sample" = 1; then sleep 10; fi
    done
)
```

| 观察结果 | 下一步 |
|---|---|
| [cpu.stat][cg] 的 nr_throttled 和 throttled_usec 增长 | 逐级查 cpu.max。200000 100000 表示每 100 ms 可用 200 ms CPU 时间，允许列表再长也只有平均两核预算 |
| [schedstat][schedstat] 第二列增量高 | 该值为可运行线程排队等待的纳秒数。对照第一列执行时间与 cpu.pressure，移走同核竞争任务 |
| 关键核或兄弟线程上网卡、存储中断集中 | 按实际驱动名调整过滤条件。先迁移关键线程，再评估把 IRQ 分配给同插槽系统核，复查 irqbalance 和网络吞吐 |

[cg]: https://docs.kernel.org/admin-guide/cgroup-v2.html
[schedstat]: https://docs.kernel.org/scheduler/sched-stats.html

<a id="cache"></a>
## 6. Uncore、预取与缓存

### Intel Uncore

```bash
u=/sys/devices/system/cpu/intel_uncore_frequency
if test -d "$u"; then
    grep -H . "$u"/*/{min,max,current}_freq_khz 2>/dev/null
fi
```

先排除远端内存和调度等待。若访存延迟仍高，在支持的平台上单独提高 Uncore 下限，保持上限不变。同步比较各域频率、核心忙时频率、封装功耗及达标吞吐。频率升高但吞吐无改善时恢复原值。接口缺失记为未知。[内核说明][uncore]

[uncore]: https://docs.kernel.org/6.2/admin-guide/pm/intel_uncore_frequency_scaling.html

### 预取与缓存

下表给出新部署的测试基线。已有生产节点保留经验证的配置。调整前固定 CPU、GPU 和内存位置，排除跨插槽分配造成的干扰。

| 选项 | 建议基线 | 调整条件与判据 |
|---|---|---|
| Hardware Prefetcher | KAYTUS KR9288-X3 保持 Enabled | 对随机访问占比高、内存带宽受限的负载，单独测试 Disabled。按单位工作量比较内存读取量，同时检查吞吐和 P99。 |
| KTI Prefetch | KR9288-X3 保持 Auto，其他平台采用厂商默认值 | 持续存在远端读取时，测试 Enabled 能否通过提前发起读取降低延迟。同步核对 UPI 流量及整机吞吐。 |
| LLC Dead Line Alloc | 保留平台默认值 | 流式访问挤占末级缓存时，测试 Disabled 对低复用缓存行分配的影响。比较缓存缺失和内存读取量。 |
| Stale AtoS | 保留平台默认值 | 该项影响一致性目录从 A 到 S 的状态转换。共享读取和读写交替应分别测试，比较跨插槽流量与尾延迟。 |

**KAYTUS KR9288-X3 的验证范围**。两台双路 Xeon 6767P 样机的[只读记录](hardware/aivres/hgx/kr9288-x3/bios-profiles/README.md)显示，BIOS 04.00.07 下硬件预取为 Enabled，KTI 预取为 Auto。关闭硬件预取的参考来自[单路 KR2280V3、Xeon 6761P 的 SPEC CPU 测试](https://www.spec.org/cpu2017/results/res2025q3/cpu2017-20250701-49042.html)。在 KR9288-X3 上应分别测试两项变更，再决定是否批量部署。

机制参考 [Intel 平台选项说明](https://spec.org/cpu2026/flags/Intel-Platform-Settings-EMR-v2.2026-08-11.html) 和 [AMD EPYC 9005 调优指南](https://docs.amd.com/api/khub/documents/HqJLF4VcKZh3WwXP1kNbLA/content)。不同代际的 Auto 策略按固件核实。SPEC CPU 成绩仅用于筛选值得验证的设置。

<a id="sst-6767p"></a>
## 7. Xeon 6767P 的 SST 调优

[6767P 产品规格](https://www.intel.com/content/www/us/en/products/sku/241845/intel-xeon-6767p-processor-336m-cache-2-40-ghz/specifications.html)列出两档 SST-PP。两档均保留全部物理核，标称 TDP 相同。切换前先确认当前档位，再判断关键线程是否受频率限制。

| SST-PP | 每插槽物理核 | 基础频率 | TDP |
|---|---:|---:|---:|
| Level 0 · Server Mode | 64 | 2.4 GHz | 350 W |
| Level 1 · Compute Mode | 64 | 2.8 GHz | 350 W |

### 固件设置与运行状态

[SMC SYS-822GS-NB3RT 快照](hardware/smc/hgx/sys-822gs-nb3rt/redfish-archives/)中的 `IntelSST_PP=Auto` 表示保留当前档位。双路支持的档位掩码不一致时，固件选择最低共同档位。菜单列出的 Level 0–4 覆盖多种处理器。6767P 只按上表两档评估。

SMC 的动态切档选项 `DynamicSST_PP` 要求 HWP Native Mode。由 BIOS 配置 SST-BF 时还要求关闭 Legacy 支持。静态选档与运行时切档分别核验。[KAYTUS KR9288-X3 快照](hardware/aivres/hgx/kr9288-x3/redfish-archives/)记录了 `Intel SST-PP=Auto`，其活动档位须从 Linux 读取。

在宿主机运行以下[只读查询][sst]。逐个封装和电源控制域记录当前档位、锁定状态及两档参数。仅查询固件公布的档位和功能。

```bash
sudo intel-speed-select --info
sudo intel-speed-select perf-profile get-config-current-level
sudo intel-speed-select perf-profile get-lock-status
for level in 0 1; do
    sudo intel-speed-select perf-profile info -l "$level"
    sudo intel-speed-select turbo-freq info -l "$level"
    sudo intel-speed-select base-freq info -l "$level"
done
sudo intel-speed-select core-power info
```

### 参数判读与测试顺序

1. **SST-PP**。对照可用 CPU 列表、各指令集基础频率、睿频分档、Uncore 频率范围和内存频率上限。[工具输出字段][fields]随平台和版本变化，缺失项记为未知。基础频率提高 400 MHz，实际忙时频率可能保持不变。
2. **SST-TF 与 SST-CP**。固定档位，按第 8 节核对服务等级和核心归属。每路直连四张 GPU 时，可按每卡一个本地物理核起测。增加优先核前核对睿频分档，并监测普通核上的通信线程。6776P 的 4.6 GHz 上限仅适用于对应型号。
3. **SST-BF**。Intel 公布每路 24 个高优先核和 40 个普通核，基础频率分别为 2.5 和 2.0 GHz。这组数量仅描述基础频率分配。用当前档位的 `base-freq info` 核对高优先核列表，单独评估普通核降频的代价。

首次对照保持绑核、内存位置和 GPU 功率上限一致，固定 BF 和 TF 状态。按第 9 节交替测试两档，每次切换后回读各域档位。若其他功能联动变化，按组合策略记录。以整机吞吐、P99 和功耗决定是否采用 Level 1。当前快照缺少同机双档负载对照，生产环境建议保留已验证档位。

[fields]: https://github.com/torvalds/linux/blob/master/tools/power/x86/intel-speed-select/isst-display.c

<a id="pct"></a>
## 8. Xeon 6776P 与 Intel PCT

下表按 Intel 官方产品规格整理。新型号查 Intel ARK 的 Max PCT cores 和 Max PCT core frequency。[6767P](https://www.intel.com/content/www/us/en/products/sku/241845/intel-xeon-6767p-processor-336m-cache-2-40-ghz/specifications.html) 与 6776P 都有 64 核，只有后者的规格页列出 PCT 核数和频率。

| Xeon | 核/插槽 | 插槽上限 | PCT 核/插槽上限 | PCT 峰值 |
|---|---:|---:|---:|---:|
| [6962P](https://www.intel.com/content/www/us/en/products/sku/244339/intel-xeon-6962p-processor-432m-cache-2-70-ghz/specifications.html) | 72 | 2 | 8 | 4.4 GHz |
| [6776P](https://www.intel.com/content/www/us/en/products/sku/243691/intel-xeon-6776p-processor-336m-cache-2-30-ghz/specifications.html) | 64 | 2 | 8 | 4.6 GHz |
| [6774P](https://www.intel.com/content/www/us/en/products/sku/243692/intel-xeon-6774p-processor-336m-cache-2-50-ghz/specifications.html) | 64 | 1 | 8 | 4.6 GHz |

### 睿频上限与物理核优先级

**SST-TF（Turbo Frequency）决定睿频上限。** 高优先级表按核心数量分档，再按指令类型给出频率上限。普通核另有频率限制（clip）。查表时要看关键线程所在的那一档。实际运行频率还受封装功耗和温度约束。

**SST-CP（Core Power）决定物理核归属。** 最多四个服务等级（CLOS 0–3），各有频率上下限。顺序模式下 CLOS 0 优先，比例模式按权重分配。一个物理核的两个 SMT 线程共用等级。线程迁移到另一颗核，就受目标核的策略约束。[Linux SST 指南][sst]

**PCT（Priority Core Turbo）在特定型号上组合使用这两项机制。** 假设第一档支持 8 个优先核，增加第 9 个可能让整组落入下一档，原先 8 个核的睿频上限也会下降。双路八卡服务器若每路直连四张卡，每卡一个关键线程，先在每路各选四个本地物理核。再看普通核上的通信线程是否因限频拖慢整机。[Intel PCT 技术说明，第 11–13 页][intel]

### 开启与识别

1. 在支持该选项的 Supermicro BIOS 里查找 `Advanced → CPU Configuration → Advanced Power Management Configuration → CPU P State Control → PCT Enable`。记录原值和分区数。选择 `Enabled`，保存并重启。对照组使用 `Disabled`。此路径来自现场操作记录，具体版本以实际菜单为准。找不到时核对型号和 OEM 说明，保留普通 Turbo 设置。
2. 在宿主机使用与内核匹配的 [Intel SST 工具][sst]。按授权读取各插槽的启用状态和优先级。遇到权限、驱动、固件锁定或 API 版本问题，标记为未知。运行时修改可能覆盖 BIOS 分配。

```bash
sudo intel-speed-select --info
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

3. 按以下顺序判读。命令中的 CPU 和等级编号都要换成本机的值。

- **睿频分档**。6776P 支持 TF 和 CP，Intel 规格未提供可切换的 PP 档位或 BF。工具支持时用 `-l 0` 查询默认睿频表。启用状态需单独确认，读不到时记为未知。
- **等级是否生效**。每个封装或独立控制的 die 选一颗 CPU 执行 `core-power info`，核对 `clos-enable-status` 和 `priority-type`。TF 或等级控制关闭时，即使查到 CLOS 0 也无法确认 PCT 生效。
- **线程用到了哪颗核**。从 `get-assoc` 中选同一路、不同等级的两颗核，分别替换 `--cpu` 和 `-c`。例如 [Intel 自定义配置，第 12 页][intel] 将 CLOS 0 设为 4600–4600 MHz、CLOS 3 设为 800–2500 MHz。这是示例配置范围。用 `taskset -pc "$tid"` 查关键线程允许使用的 CPU。若跨等级，分别固定在两颗本地核上运行同一负载，对照忙时频率 `Bzy_MHz` 和整机吞吐。

### 优先核分配

[NVIDIA 的双路 6776P 示例][nv]中，首个插槽的优先核对应逻辑 CPU 0、1、16、17、32、33、48、49 及其兄弟线程。四张本地 GPU 可各分两个优先核给关键提交线程。把后台线程放在其他物理核，观察普通核是否拖慢数据准备。核号由本机映射决定。若固件锁定分配，保留原配置，只比较线程位置。

#### DGX B300 双路 6776P 的四分区示例

在这台机器的 BIOS 中，`PCT Enable = Enable`，`Maximum PCT Partitions per Socket = 08` 是分区上限，实际选择 `PCT Partition Count = 4 Partitions`。按 [Intel PCT 图 4-1、4-2][intel] 的默认选择规则，`PCT Core Selection = 0` 表示从每个分区的第一个核开始选。每路 64 个物理核分为 4 组，每组 16 核。每路 8 个高优先级核（HP）平均分配，每组取前 2 核。双路合计 16 个 HP 物理核，开启 SMT 后对应 32 个逻辑 CPU。

下表假设 Linux 先按插槽连续编号各物理核的第一个线程（0–63、64–127），再为同核的另一线程加 128。路内序号从 0 开始。**表中的 Linux CPU 号是预期值，绑定前须在目标机核对。**

| 插槽 | 分区 | 路内物理核范围 | 路内 HP 核 | Linux CPU（第一线程） | Linux CPU（兄弟线程） |
|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 0–15 | 0, 1 | 0, 1 | 128, 129 |
| 0 | 1 | 16–31 | 16, 17 | 16, 17 | 144, 145 |
| 0 | 2 | 32–47 | 32, 33 | 32, 33 | 160, 161 |
| 0 | 3 | 48–63 | 48, 49 | 48, 49 | 176, 177 |
| 1 | 0 | 0–15 | 0, 1 | 64, 65 | 192, 193 |
| 1 | 1 | 16–31 | 16, 17 | 80, 81 | 208, 209 |
| 1 | 2 | 32–47 | 32, 33 | 96, 97 | 224, 225 |
| 1 | 3 | 48–63 | 48, 49 | 112, 113 | 240, 241 |

先用 `lscpu -e=CPU,SOCKET,CORE,NODE` 核对插槽和物理核，再查 `cat /sys/devices/system/cpu/cpu0/topology/thread_siblings_list`，将 `cpu0` 换成待核对的 CPU。按上节逐核核对 CLOS 归属、频率限制和启用状态。一次 DGX B300 只读检查中，每路两个有核心的功耗域各自返回 CLOS 0 序号 `0, 1, 16, 17`。这些序号在各域内独立计数，不能直接传给 `taskset`。该次检查未逐一验证表中的 Linux 编号。仅凭 BIOS 选项、CLOS 分配或一次 `cpupower monitor` 的高频线程占比，均无法确认 PCT 已在运行时生效。

#### DGX B300 · 6776P · 2026-12-23

同一台机器重启前后对照，BIOS 01.00.08，微码 0x1000405，内核 7.0.0-1010-nvidia。两次均为 intel_pstate active，governor 和 EPP 均为 performance，睿频开启，硬件范围 0.8–4.6 GHz。用 `cpupower -c 0,1,64,65 frequency-info` 对照 sysfs 的全部 256 个策略。`cpupower monitor -i 2` 连采三轮，每轮按 256 个逻辑 CPU 汇总。

| PCT / VMX | 策略 GHz | Mperf Freq 中位数 MHz | ≥ 4000 MHz 的逻辑 CPU 数 | 平均 C0 (%) |
|---|---|---|---|---|
| On / On | 4.6–4.6 | 2289 / 2290 / 2304 | 15 / 9 / 6 | 0.094 / 0.050 / 0.057 |
| Off / Off | 0.8–4.6 | 4044 / 3874 / 3958.5 | 147 / 81 / 116 | 1.023 / 1.625 / 0.950 |

策略上下限与采样频率是不同指标。VMX、启动时长和负载也发生变化。低负载采样无法单独量化 PCT 的影响，也不能据此推断训练吞吐。

[intel]: https://cdrdv2-public.intel.com/846906/846906_PCT_Technology_Technical_Article_Rev_1_5_1.pdf
[sst]: https://www.kernel.org/doc/html/next/admin-guide/pm/intel-speed-select.html
[nv]: https://docs.nvidia.com/ai-enterprise/planning-resource/optimizing-vm-configuration-ai-inference-blackwell-ultra-hgx/configuring-virtual-machines/

<a id="test"></a>
## 9. 推理容量测试与配置验收

### 测试矩阵

| 请求分布 | 低负载 | 生产负载 | 逐级加压 |
|---|---|---|---|
| 短输入、长输出 | ITL 基线 | ITL P99、TPOT | 输出 Token/s 及停顿 |
| 长输入、短输出 | TTFT 基线 | 排队及预填充 | 首 Token 达标边界 |
| 生产混合流量 | 空闲后首请求 | 按输入长度分组 | 可持续达标请求率 |

**先筛选，再测容量。** 固定请求轨迹和实际到达率，比较单项配置。对入选配置逐级提高到达率，在最后通过与首次失败之间缩小步长。每档核对实际发出量、完成量和积压趋势。压测端限速或队列持续增长的结果不能用于报送容量。

达标请求率 = 同时满足全部请求级目标的成功请求数 ÷ 测量秒数。另报输出 Token/s、超时和失败率。明确 ITL 的统计口径。下例按全部相邻输出间隔计算 P99，另按请求统计 TTFT。[vLLM 的请求级条件](https://docs.vllm.ai/en/latest/cli/bench/serve/#goodput)支持 TTFT、TPOT 和端到端延迟，ITL 单独验收。

### 示例：选择上线配置

假设 TTFT P99 ≤ 500 ms，ITL P99 ≤ 50 ms。各档功耗、错误率和积压均合格。以下为演示数据。

| 配置 | 到达请求/s | TTFT P99 (ms) | ITL P99 (ms) | 通过 |
|---|---:|---:|---:|---|
| A | 80 | 450 | 44 | 是 |
| A | 90 | 550 | 48 | 否 |
| B | 90 | 470 | 46 | 是 |
| B | 100 | 490 | 58 | 否 |

目标为每秒 90 个请求时，选择 B。A 在该速率下首 Token 延迟超限，B 在每秒 100 个请求时输出间隔超限。已测通过的最高档分别为 80 和 90。报告容量增幅前，应在两个边界附近加密测试并复测。

### PCT 与绑核的独立对照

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

按每对计算吞吐变化 `(B/A−1)×100%` 和延迟降幅 `(1−B/A)×100%`，汇总中位数和范围。若方向反复或变化小于基线波动，记录为收益未超过基线波动。回退后重跑基准，检查环境漂移。

<a id="evidence"></a>
## 10. 公开测试的适用范围

- [AMD](https://www.amd.com/en/products/processors/server/epyc/ai/9004-host-cpu-gpu.html) 使用定制双路 EPYC 9554 和八张 H100。CPU 从 2 提至 3 GHz 时，Llama 2 7B 微调平均耗时由 649.38 秒降至 507.10 秒。等工作量换算吞吐提升约 28%。这是概念验证。
- [Supermicro 与 Intel](https://www.supermicro.com/products/brief/product-brief-Supermicro-Intel-PCT-Benefits.pdf) 的八卡 B300、Qwen3-235B、100K 上下文测试报告了 121 和 218 tokens/s 的达标吞吐。图 1 比较不同 SKU，无法从中分离同一处理器开关 PCT 的收益。延迟门槛会放大达标请求数的变化。
- [vLLM PR 43270](https://github.com/vllm-project/vllm/pull/43270) 在已开启 PCT 的 DGX B300 上同时调整 worker 和 EngineCore 亲和性，输入 32,000、输出仅 2 个 Token，总 Token 吞吐提高 64.4%。该结果主要反映长输入处理，无法预测持续生成速度。该实验无法单独量化 PCT 开关的收益。
