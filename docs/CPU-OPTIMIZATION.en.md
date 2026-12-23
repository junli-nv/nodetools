# BIOS and Linux CPU tuning for GPU inference

[Chinese edition](CPU-OPTIMIZATION.md) · [Index](README.md)

[Diagnosis](#start) · [BIOS](#bios) · [Linux](#policy) · [NUMA](#map) · [Scheduling](#sched) · [Uncore](#cache) · [6767P](#sst-6767p) · [PCT](#pct) · [Acceptance](#test) · [Evidence](#evidence)

<a id="start"></a>
## 1. Inference bottleneck diagnosis

### How CPU behavior affects inference

| Inference objective | CPU mechanisms | Evidence to seek |
|---|---|---|
| Reduce time to first token (TTFT) | Dispatch, single-thread speed, wake latency and locality | Fix prompt length and arrival rate. Separate queuing, host preparation and GPU prefill |
| Reduce inter-token latency (ITL) | Preemption, migration and low busy clocks | Match late launches to GPU gaps. Check collective waits and output buffering |
| Increase serving capacity | Physical cores, CPU quota and memory bandwidth | Hold GPU settings fixed and compare qualifying requests per second after adding local cores |
| Reduce tail latency | IRQs, SMT contention, idle exits and quota throttling | Correlate TTFT and ITL P99 spikes separately with host interference |

[Metric definitions][metrics]. TTFT includes network and queue time. Mean time per output token (TPOT) can obscure individual stalls. Retain the ITL distribution for streaming tests.

[metrics]: https://docs.nvidia.com/nim/benchmarking/llm/latest/metrics.html

### Select the first experiment

Select the configuration that sustains the highest request rate within first-token, streaming, error and power limits. Capture a baseline before choosing a test below. Start new hosts at [firmware setup](#bios) and qualify them with the [capacity test](#test).

| Symptom | Correlate over the same interval | First comparison |
|---|---|---|
| Slow first token after a burst gap | Wake latency and queue time | Replay identical gaps with one idle limit changed |
| Pauses during generation | GPU gaps and runnable delay of the submitting thread | Reserve a local core with an idle sibling |
| Early throughput plateau | Quota throttling and run queue delay | Remove the test quota bottleneck before varying core count |
| One slow rank or host | GPU, NIC, CPU and page locality | Hold transport fixed and change CPU then memory placement |

If shorter CPU waits or execution times leave GPU gaps and goodput unchanged across repeated trials, retain the baseline and investigate device execution, communication and queuing.

### Priorities by deployment

| Deployment | First comparison | Acceptance measure |
|---|---|---|
| Interactive, light load | [Dedicated cores](#map), then priority and idle policies | Tail TTFT, ITL and idle power |
| High concurrency | [Quota and runnable delay](#sched), then SMT and core count | Sustained rate within latency limits |
| Long context | [Local pages](#map), then uncore policy | TTFT at matched input length and cache hit rate |
| Colocated instances | Separate physical cores and siblings before testing [cache contention](#cache) | Per-instance tails and aggregate throughput |
| Multiple hosts | Align GPU, NIC and communication threads. Avoid [busy IRQs](#sched) | Slowest rank and cluster throughput |

<a id="bios"></a>
## 2. Firmware starting points

The SMC column uses firmware defaults from the [SYS-822GS-NB3RT archive](hardware/smc/hgx/sys-822gs-nb3rt/redfish-archives/) with BMC 01.12.02.03 and a 6767P. A dash marks unverified or inapplicable entries. Default refers to local firmware. For example, KTI Prefetch was active as Enabled with a default of Auto. Retain validated settings on production hosts.

The bare-metal deployment requires one NUMA domain per socket and CPU virtualization disabled. Use the remaining settings as trial baselines. Record active values, firmware revision and any profile overrides first.

### Intel Xeon 6 starting configuration for inference

| Control | SMC default | Trial baseline | Rationale |
|---|---|---|---|
| Workload Profile | Disabled | Disabled | Allow manual policy control |
| Turbo Mode | Enabled | Enabled | Permit turbo |
| SpeedStep | Enabled | Enabled | Retain dynamic scaling |
| Hardware P-States | Native Mode | Native Mode | Check HWP and driver |
| Power Performance Tuning | OS Controls EPB | OS Controls EPB | Delegate preference to Linux |
| Linux EPP | — | performance | OS trial in Section 3 |
| Latency Optimized Mode | Auto | Enabled | Check Auto semantics first |
| NUMA | Enabled | Enabled | Maintain socket locality |
| SNC | Auto | Disabled | One domain per socket |
| Node Interleaving | — | Disabled | Keep memory socket-local |
| Intel Virtualization Technology | Enabled | Disabled | Bare-metal policy |
| Hyper-Threading | — | Enabled | Compare exclusive cores and SMT off |
| Package C-State | Auto | Auto | Test for slow first requests after idle |
| Core C-states | — | Default | Separate from package limits |
| Hardware Prefetcher | Enabled | Enabled | Test off for bandwidth-heavy random reads |
| KTI Prefetch | Auto | Auto | Test on for slow remote reads |
| LLC Dead Line Alloc | Enabled | Enabled | Test off for cache pollution |
| Stale AtoS | Auto | Auto | Compare shared reads and write contention |
| Uncore Frequency | — | Default | Measure memory latency first |
| 6767P SST-PP | Auto | Auto | Read active level before testing 0 and 1 |
| 6776P PCT | — | Off / On | Compare on identical cores in Section 8 |

### AMD EPYC

| BIOS control | Starting point | Decision |
|---|---|---|
| NPS / L3 Cache as NUMA Domain / SVM | NPS1 / Disabled / Disabled | Verify CPU and memory locality |
| Core Performance Boost / CPPC | Enable where supported | Check Linux driver and preference |
| SMT | Enabled | Test exclusive physical cores first |
| Global / DF C-states | Defaults | Compare latency and power separately |
| Determinism | Platform policy | Compare the slowest host and aggregate throughput |

[AMD EPYC 9005 platform reference](https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/58479_amd-epyc-9005-tg-hpc.pdf)

**After reboot**, check active settings and the socket map in Section 4. Disable virtual NUMA where exposed. Account for memory-only nodes separately. VMX and SVM policy leaves VT-d and IOMMU independent. Exclude trials with pending changes only.

### Frequency, power and wake latency

| Observation | Experiment and decision |
|---|---|
| Changing Intel EPB has no effect | With Power Performance Tuning set to OS Controls EPB, check HWP and EPP first. Leave SpeedStep and Hardware P-States unchanged for this test. Hardware chooses frequency within power, thermal and policy limits. |
| Busy cores fall below expectations | Check Turbo Boost or AMD Core Performance Boost and OS boost limits. Compare the same core under light parallelism, all-core load and combined CPU/GPU load. Use separate targets for each. |
| Bursty submissions have long tails | Test latency mode and idle limits independently. On AMD separate Global C-state Control from Data Fabric C-states. Check deep residency, wake latency, workload P99 and idle watts together. |
| EPYC hosts vary at equal power limits | Where available, enable manual Determinism Slider selection. Performance targets consistency across parts. Power lets individual parts exploit the budget. Compare slowest node, spread and aggregate throughput. |

Explicitly enabling Latency Optimized Mode provides a consistent fleet setting. On Supermicro SYS-822GS-NB3RT BIOS 2.0, Auto already selects Enabled according to the firmware description. Compare Disabled with Enabled at fixed C-state settings to measure the effect.

<a id="policy"></a>
## 3. Linux frequency and idle policy

Set `cpu` to the logical CPU used by the submitting thread. Repeat for each relevant policy and socket. Treat missing attributes as unknown.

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

**Intel active with HWP.** The performance governor requests EPP 0, falling back to EPB where EPP is unavailable. Rewriting EPB on an EPP system is unlikely to help. Check for `no_turbo=1` and inspect both `scaling_max_freq` in kHz and `max_perf_pct`.

**AMD.** Active mode delegates selection to hardware with EPP guidance. Guided mode lets the OS supply a range. Passive mode takes a performance request from the governor. Explicit affinity limits the scheduler's ability to use preferred cores.

### Controlled EPP comparison

Use a privileged Bash shell on a dedicated test host. Check `affected_cpus` and policy management services. Keep the governor fixed and measure the original policy. Skip this test if writes are unsupported or the target is already active. For a numeric preference verify that the driver accepts it on restore. Run the workload in another terminal and press Enter to restore.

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

Read back the preference during and after the run. Investigate any service that resets it. See the kernel guides for [Intel](https://docs.kernel.org/admin-guide/pm/intel_pstate.html) and [AMD](https://docs.kernel.org/admin-guide/pm/amd-pstate.html).

<a id="load"></a>
### Low frequency under the performance governor

Collect per-core and socket rows under steady load. Compare thermal counters before and after where available. Access depends on hardware and permissions.

```bash
grep -H . /sys/devices/system/cpu/cpu*/thermal_throttle/*throttle_count 2>/dev/null
sudo turbostat --quiet --interval 1 --num_iterations 10
```

Illustrative readings

```text
CPU    Busy%    Avg_MHz    Bzy_MHz
 16     25.0       1000       4000
 17    100.0       2300       2300
```

CPU 16 runs at 4 GHz while busy. Its duty cycle explains the 1 GHz average. Check for data, synchronization or scheduler waits. CPU 17 stays busy. Check frequency limits and PCT class. Move that thread to a free core on the same socket with memory fixed to test priority and sibling contention.

For socket-wide drops align package watts, temperature and throttle counts. A rise in thermal events supports a thermal diagnosis. Confirm power limiting with platform events. If the drop only occurs under combined load, check chassis power and airflow.

### First request after idle

```bash
cpu=0
d=/sys/devices/system/cpu/cpu$cpu
cat "$d/topology/thread_siblings_list"
grep -H . "$d"/cpuidle/state*/{name,latency,usage,time}
```

Select the logical CPU running the critical thread. Compare changes in usage and time across identical bursts. [CPUIdle](https://docs.kernel.org/admin-guide/pm/cpuidle.html) reports a driver latency parameter. Measure the first request after each gap separately from subsequent requests. Restrict one deep state and compare TTFT against idle power. For persistent stalls, check scheduling first.

<a id="map"></a>
## 4. GPU locality and SMT

For one domain per socket start with Intel SNC off or AMD NPS1 with L3 Cache as NUMA Domain off. Keep inter-socket memory interleaving off. Check the resulting topology. A single EPYC domain may span CCDs. Compare sharing L3 with distributing threads. Remap GPUs, NICs and memory when testing finer domains.

```bash
pid=12345
lscpu -e=CPU,CORE,SOCKET,NODE
nvidia-smi topo -m
taskset -apc "$pid"
ps -L -p "$pid" -o tid,psr,pcpu,comm
grep -E '^(Cpus|Mems)_allowed_list' "/proc/$pid/status"
numastat -p "$pid"
```

Substitute the worker PID. Compare each thread mask with the last CPU used (`PSR`). Page residency from `numastat` needs hardware traffic counters to establish remote access rates.

On a two-socket host with 64 physical cores and four local GPUs per socket, reserving eight cores per socket leaves up to 14 per GPU. Recalculate from the actual allocation. Sweep 4, 8 and 14 physical cores per GPU. Compare scheduler delay on the slowest worker and system throughput. Add SMT siblings in a separate trial.

Assume CPUs 2–5 represent distinct physical cores local to GPU and memory node 0. Replace the IDs and `./app` with a representative command. Launch the same input three times.

```bash
./app
taskset -c 2-5 ./app
numactl --physcpubind=2-5 --preferred=0 ./app
```

Bind before allocating buffers. The last trial permits fallback. Expect little change if pages were already local. Compare two samples of `/proc/interrupts` and move critical threads off busy NIC interrupt cores before changing IRQ policy.

### SMT trials

| SMT state | Critical thread placement | Question |
|---|---|---|
| On, shared | Sibling available to other work | Production capacity |
| On, exclusive | Same core, move other work and busy IRQs off its sibling | Cost of sibling contention |
| Off | Rebuild the same physical allocation after reboot | Net effect including reduced background capacity |

For a service spanning sockets, reserve separate cores for shared scheduling. Place each GPU worker and its pages locally. Ensure the parent mask permits all worker placements. [NVIDIA communication guidance](https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/troubleshooting/performance_and_tuning.html)

<a id="sched"></a>
## 5. CPU quotas, scheduling and interrupts

Run on the host with the standard cgroup v2 mount. Substitute the service PID and critical thread ID. Compare counter deltas over a steady interval.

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

| Evidence | Next test |
|---|---|
| [cpu.stat][cg] shows rising nr_throttled and throttled_usec | Inspect cpu.max up the hierarchy. A quota of 200000 per 100000 µs averages two CPUs even with a wide mask |
| Large increase in [schedstat][schedstat] column two | Compare runnable wait in ns with execution time in column one and CPU pressure. Move competing work off the core |
| NIC or storage interrupts land on the core or its sibling | Match local driver names. Move the thread first. Test IRQs on local housekeeping cores and recheck irqbalance and network throughput |

[cg]: https://docs.kernel.org/admin-guide/cgroup-v2.html
[schedstat]: https://docs.kernel.org/scheduler/sched-stats.html

<a id="cache"></a>
## 6. Uncore, prefetch and cache policy

### Intel Uncore

```bash
u=/sys/devices/system/cpu/intel_uncore_frequency
if test -d "$u"; then
    grep -H . "$u"/*/{min,max,current}_freq_khz 2>/dev/null
fi
```

Resolve remote memory and scheduling delays first. If memory latency remains high, test a higher uncore floor at the same ceiling where supported. Track each domain, busy core clocks, package power and goodput together. Restore the baseline if higher clocks deliver no benefit. Missing interfaces leave the result unknown. [Kernel reference][uncore]

[uncore]: https://docs.kernel.org/6.2/admin-guide/pm/intel_uncore_frequency_scaling.html

### Prefetch and cache policy

Use the following starting points for new deployments. Retain validated production settings. Fix CPU, GPU and page placement before testing.

| Control | Baseline | When to evaluate a change |
|---|---|---|
| Hardware Prefetcher | Enabled on KR9288-X3 | For bandwidth-limited random access, test Disabled. Measure memory reads per unit of work, throughput and P99 latency. |
| KTI Prefetch | Auto on KR9288-X3, platform default elsewhere | For sustained remote reads, test Enabled. Measure whether earlier reads reduce latency and track UPI traffic and throughput. |
| LLC Dead Line Alloc | Platform default | If streaming data displaces reusable lines, test Disabled to restrict admission of low-reuse lines. Compare cache misses and memory reads. |
| Stale AtoS | Platform default | This setting affects directory transitions from A to S. Measure inter-socket traffic and tail latency separately for shared reads and alternating reads and writes. |

**KAYTUS KR9288-X3 evidence.** [Read-only checks](hardware/aivres/hgx/kr9288-x3/bios-profiles/README.md) on two dual-socket Xeon 6767P systems running BIOS 04.00.07 recorded Hardware Prefetcher enabled and KTI Prefetch on Auto. The reference for disabling hardware prefetch comes from a [single-socket KR2280V3 with a Xeon 6761P](https://www.spec.org/cpu2017/results/res2025q3/cpu2017-20250701-49042.html). Measure each change independently on the target GPU platform before fleet deployment.

See [Intel platform settings](https://spec.org/cpu2026/flags/Intel-Platform-Settings-EMR-v2.2026-08-11.html) and the [AMD EPYC 9005 guide](https://docs.amd.com/api/khub/documents/HqJLF4VcKZh3WwXP1kNbLA/content). Check Auto behavior by generation. Use SPEC CPU results to select experiments and measure gains on the GPU workload.

<a id="sst-6767p"></a>
## 7. Xeon 6767P performance profiles

Start with the active profile on each socket. [Intel specifies two SST-PP levels for the 6767P](https://www.intel.com/content/www/us/en/products/sku/241845/intel-xeon-6767p-processor-336m-cache-2-40-ghz/specifications.html). Compute Mode raises the rated base frequency by 400 MHz while retaining all 64 cores. The change in busy frequency depends on the workload.

| SST-PP | Physical cores per socket | Base frequency | TDP |
|---|---:|---:|---:|
| Level 0 · Server Mode | 64 | 2.4 GHz | 350 W |
| Level 1 · Compute Mode | 64 | 2.8 GHz | 350 W |

### Establish the running configuration

The [Supermicro SYS-822GS-NB3RT firmware descriptions](hardware/smc/hgx/sys-822gs-nb3rt/redfish-archives/) define `IntelSST_PP=Auto` as retaining the current level. If socket masks differ, firmware selects the lowest common level. The menu covers levels 0–4 across processor models. Restrict the 6767P comparison to levels 0 and 1.

On this platform, `DynamicSST_PP` requires HWP Native Mode for runtime switching. Firmware configuration of SST-BF requires HWP Native Mode with No Legacy Support. Verify static selection and runtime switching separately. The [KAYTUS KR9288-X3 captures](hardware/aivres/hgx/kr9288-x3/redfish-archives/) show `Intel SST-PP=Auto`. Read the active level from Linux on each host.

Use the [read-only SST queries][sst] below for supported levels and features. Record lock status and results per package and power domain.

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

### Isolate the effects of each control

1. **SST-PP.** Compare enabled CPUs, instruction-specific base frequencies, turbo limits, uncore range and maximum memory frequency. [Reported fields][fields] vary by platform and tool version. Mark missing values as unknown.
2. **SST-TF and SST-CP.** Hold the profile constant. Verify class membership as described in Section 8. For four local GPUs per socket, start with one local physical core per GPU. Check the next turbo limit before expanding the priority set. Monitor communication threads on ordinary cores. The 6776P peak of 4.6 GHz does not apply to the 6767P.
3. **SST-BF.** Intel lists 24 high-priority cores at 2.5 GHz and 40 low-priority cores at 2.0 GHz per socket. These counts describe base frequency allocation only. Check the active level's `base-freq info` for the CPU list and measure the effect on low-priority work separately.

For the first trial, hold BF, TF, affinity, memory placement and GPU power limits constant. Alternate profiles using Section 9 and verify each domain after every switch. Report coupled changes as a combined policy. Keep the validated production profile until a same-host comparison establishes a benefit within throughput, P99 and power targets. The archived captures provide firmware settings only.

[fields]: https://github.com/torvalds/linux/blob/master/tools/power/x86/intel-speed-select/isst-display.c

<a id="pct"></a>
## 8. Xeon 6776P and Intel Priority Core Turbo

Intel lists the following PCT limits for each processor. For newer parts look up Max PCT cores and Max PCT core frequency in Intel ARK. The [6767P](https://www.intel.com/content/www/us/en/products/sku/241845/intel-xeon-6767p-processor-336m-cache-2-40-ghz/specifications.html) has the same core count as the 6776P but its specification omits PCT limits.

| Xeon | Cores/socket | Max sockets | Max priority cores/socket | Peak PCT |
|---|---:|---:|---:|---:|
| [6962P](https://www.intel.com/content/www/us/en/products/sku/244339/intel-xeon-6962p-processor-432m-cache-2-70-ghz/specifications.html) | 72 | 2 | 8 | 4.4 GHz |
| [6776P](https://www.intel.com/content/www/us/en/products/sku/243691/intel-xeon-6776p-processor-336m-cache-2-30-ghz/specifications.html) | 64 | 2 | 8 | 4.6 GHz |
| [6774P](https://www.intel.com/content/www/us/en/products/sku/243692/intel-xeon-6774p-processor-336m-cache-2-50-ghz/specifications.html) | 64 | 1 | 8 | 4.6 GHz |

### Turbo limits and physical core priorities

**SST-TF (Turbo Frequency)** sets the turbo limits for high- and low-priority cores. Read the high-priority table by core count and instruction mix. The low-priority clip limits the remaining cores. These limits describe what the processor permits under the current profile. Power and temperature still determine how much frequency it can sustain.

**SST-CP (Core Power)** associates physical cores with up to four classes of service (CLOS 0–3). In ordered mode, class 0 has first priority. Proportional mode uses weights. Check each class's frequency bounds and the active priority mode. Both SMT threads share the core's class. A thread that migrates takes on the destination core's policy. [Linux SST guide][sst]

**PCT (Priority Core Turbo)** combines these controls on selected SKUs. With an eight-core first bucket, assigning a ninth high-priority core can move the group to a lower turbo limit. If eight GPUs each need one CPU thread, count the GPUs local to each socket and reserve one physical core per thread there. Leave room for communication on that socket and check its busy clocks after enabling PCT. [Intel PCT technical article, pp. 11–13][intel]

### Firmware configuration and runtime verification

On Supermicro firmware that exposes the control, look under `Advanced → CPU Configuration → Advanced Power Management Configuration → CPU P State Control → PCT Enable`. This field example varies by firmware. Record the original value and partition count. Select `Enabled`, save and reboot. Use `Disabled` for the control run. If absent, consult the OEM for that SKU and leave ordinary Turbo unchanged.

Use the [SST tool][sst] matching the host kernel. Runtime changes may override BIOS placement. If permissions, firmware locks or API compatibility prevent inspection, record the state as unknown.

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

Read the results in order. Substitute local IDs before running the examples.

1. **Turbo limits.** The 6776P supports TF and CP. Intel lists PP and BF as unavailable. Use level 0 to query the default turbo table if exposed. Check enablement separately. Record unavailable telemetry as unknown.
2. **Class policy.** Run `core-power info` on one CPU per package or die. Check `clos-enable-status` and `priority-type`. Confirm that TF and class control are active before interpreting CLOS 0 as a priority assignment.
3. **Placement.** Use `get-assoc` to pick two local CPUs in different classes. Match `--cpu` and `-c` to each result. For example, Intel's custom policy sets CLOS 0 to 4600–4600 MHz and CLOS 3 to 800–2500 MHz. These are example bounds. Check `taskset -pc "$tid"` and sample `Bzy_MHz` under load on the selected cores. If the mask spans both classes, pin one thread to a single local core for the comparison. [Intel example, p. 12][intel]

### Allocate priority cores

In [NVIDIA's dual 6776P example][nv], socket 0 has priority CPUs 0, 1, 16, 17, 32, 33, 48 and 49 plus their SMT siblings. Try two priority cores per local GPU for submission threads. Keep background work on separate physical cores and check whether ordinary cores can keep up with input preparation. Derive IDs locally. If firmware locks the map, compare placement alone.

#### Four partitions on a dual-socket DGX B300 with Xeon 6776P

The BIOS shows `PCT Enable = Enable`. `Maximum PCT Partitions per Socket = 08` gives the upper limit. `PCT Partition Count = 4 Partitions` selects four partitions per socket. Under the default selection rule in [Intel PCT Figures 4-1 and 4-2][intel], `PCT Core Selection = 0` starts at the first core in each partition. Each socket divides 64 physical cores into four groups of 16. Distributing eight high-priority (HP) cores evenly selects the first two cores in each group. Across both sockets, 16 HP cores provide 32 logical CPUs with SMT enabled.

The example assumes Linux numbers the first threads consecutively by socket (0–63 and 64–127) and adds 128 for their SMT siblings. Core positions start at zero on each socket. **Verify these expected Linux CPU IDs on the target host before pinning threads.**

| Socket | Partition | Core positions on socket | HP positions on socket | Linux CPUs (first threads) | Linux CPUs (siblings) |
|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 0–15 | 0, 1 | 0, 1 | 128, 129 |
| 0 | 1 | 16–31 | 16, 17 | 16, 17 | 144, 145 |
| 0 | 2 | 32–47 | 32, 33 | 32, 33 | 160, 161 |
| 0 | 3 | 48–63 | 48, 49 | 48, 49 | 176, 177 |
| 1 | 0 | 0–15 | 0, 1 | 64, 65 | 192, 193 |
| 1 | 1 | 16–31 | 16, 17 | 80, 81 | 208, 209 |
| 1 | 2 | 32–47 | 32, 33 | 96, 97 | 224, 225 |
| 1 | 3 | 48–63 | 48, 49 | 112, 113 | 240, 241 |

Check socket and core IDs with `lscpu -e=CPU,SOCKET,CORE,NODE`. Run `cat /sys/devices/system/cpu/cpu0/topology/thread_siblings_list` for each candidate, replacing `cpu0` as needed. Follow the preceding steps to check CLOS assignments, frequency limits and enablement. In one read-only DGX B300 check, each of the two populated power domains per socket reported CLOS 0 positions `0, 1, 16, 17`. Each domain numbers its cores independently. Do not pass these positions directly to `taskset`. That check did not verify every Linux CPU ID in the table. BIOS settings, CLOS assignments or the share of high-frequency threads in one `cpupower monitor` sample alone cannot establish runtime PCT activation.

#### DGX B300 · 6776P · 2026-12-23

Same host before and after a reboot, BIOS 01.00.08, microcode 0x1000405, kernel 7.0.0-1010-nvidia. Both runs used intel_pstate active, performance governor and EPP, turbo enabled and 0.8–4.6 GHz hardware limits. Compare `cpupower -c 0,1,64,65 frequency-info` with all 256 policies in sysfs. Each `cpupower monitor -i 2` row below summarizes three samples across 256 logical CPUs.

| PCT / VMX | Policy GHz | Median Mperf Freq (MHz) | CPUs ≥ 4000 MHz | Mean C0 (%) |
|---|---|---|---|---|
| On / On | 4.6–4.6 | 2289 / 2290 / 2304 | 15 / 9 / 6 | 0.094 / 0.050 / 0.057 |
| Off / Off | 0.8–4.6 | 4044 / 3874 / 3958.5 | 147 / 81 / 116 | 1.023 / 1.625 / 0.950 |

Policy limits differ from measured frequencies. VMX, uptime and load also changed. These low-activity samples cannot isolate the PCT effect or predict training throughput.

[intel]: https://cdrdv2-public.intel.com/846906/846906_PCT_Technology_Technical_Article_Rev_1_5_1.pdf
[sst]: https://www.kernel.org/doc/html/next/admin-guide/pm/intel-speed-select.html
[nv]: https://docs.nvidia.com/ai-enterprise/planning-resource/optimizing-vm-configuration-ai-inference-blackwell-ultra-hgx/configuring-virtual-machines/

<a id="test"></a>
## 9. Inference capacity and acceptance criteria

### Workload matrix

| Request mix | Light load | Production rate | Rate sweep |
|---|---|---|---|
| Short prompts, long outputs | Baseline ITL | ITL P99 and TPOT | Output tokens/s and stalls |
| Long prompts, short outputs | Baseline TTFT | Queue and prefill | First-token limit |
| Production replay | First request after idle | Split by prompt length | Sustainable request rate |

**Screen settings before measuring capacity.** Replay the same trace at a matched arrival rate. Increase offered load for each finalist, refining the interval between the last pass and first failure. Check actual arrivals, completions and backlog. Reject client-limited runs and growing queues.

Request goodput counts successful requests meeting all per-request limits per measured second. Report output tokens/s, timeouts and errors separately. The example pools adjacent token intervals for ITL P99 and measures TTFT per request. [vLLM request criteria](https://docs.vllm.ai/en/latest/cli/bench/serve/#goodput) cover TTFT, TPOT and end-to-end latency. Check ITL separately.

### Worked example

Illustrative limits are 500 ms for TTFT P99 and 50 ms for ITL P99. All trials meet power, error and backlog limits.

| Policy | Arrivals/s | TTFT P99 (ms) | ITL P99 (ms) | Pass |
|---|---:|---:|---:|---|
| A | 80 | 450 | 44 | Yes |
| A | 90 | 550 | 48 | No |
| B | 90 | 470 | 46 | Yes |
| B | 100 | 490 | 58 | No |

For a 90 requests/s target, select B. A exceeds the first-token limit at 90. B fails the streaming limit at 100. The highest passing rates tested are 80 and 90. Repeat near both boundaries before reporting a capacity gain.

### Controlled comparison of PCT and placement

Agree on limits for power, errors and P99 latency. Fix hardware, firmware, GPU power cap, container, model, parallelism, input, concurrency, memory policy and cache state. Warm up to stable clocks and throughput. Alternate AB and BA order for at least five pairs where practical. Wait for device completion before stopping the timer.

| Run | PCT | Placement | Comparison |
|---|---|---|---|
| A | Off | Default | Baseline |
| B | On | Default | Overall effect with default scheduling |
| C | Off | D's physical cores | Pinning versus A |
| D | On | Priority cores | Switch effect versus C at fixed placement |
| E | On | Equal count of ordinary cores on the same NUMA node | Placement versus D |

Map priority cores first. Verify actual masks even for automatic policies. Match siblings, memory and service placement for C and D. Repeat with a single change to core count per GPU, SMT, frequency policy or prefetch depth.

| Run | Active settings and CPU IDs | Requests or samples | Throughput | P50/P95/P99 | Goodput | Power/errors | Decision |
|---|---|---:|---:|---|---:|---|---|
| A/1 | | | | | | | |

Calculate throughput gain `(B/A−1)×100%` and latency reduction `(1−B/A)×100%` per pair. Report median and range. Treat inconsistent changes or effects within baseline variation as inconclusive. Repeat the baseline after rollback to detect drift.

<a id="evidence"></a>
## 10. Scope of published benchmarks

- [AMD](https://www.amd.com/en/products/processors/server/epyc/ai/9004-host-cpu-gpu.html) tested two custom EPYC 9554 processors with eight H100s. Raising CPU frequency from 2 to 3 GHz reduced mean Llama 2 7B fine-tuning time from 649.38 to 507.10 seconds. At fixed work this implies about 28% more throughput in that proof of concept.
- [Supermicro and Intel](https://www.supermicro.com/products/brief/product-brief-Supermicro-Intel-PCT-Benefits.pdf) reported 121 and 218 tokens/s of goodput for Qwen3-235B with 100K context on eight B300s. Figure 1 compares different SKUs, limiting attribution to PCT alone. Small latency changes near a service threshold can substantially shift the number of qualifying requests.
- [vLLM PR 43270](https://github.com/vllm-project/vllm/pull/43270) reports 64.4% higher total token throughput on a DGX B300 with PCT already active. Each request had 32,000 input and only two output tokens. The result primarily reflects prompt processing. Worker and EngineCore placement changed together. The benchmark leaves the independent effect of switching PCT on unmeasured.
