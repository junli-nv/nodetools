# BIOS and Linux CPU tuning for GPU servers

[Chinese edition](CPU-OPTIMIZATION.md) · [Index](README.md)

When a few eight-GPU servers lag behind their peers, compare a slow host with a healthy one at the same point in the workload. Identify the thread submitting GPU work, its physical core, its busy frequency and the socket supplying its data. A machine-wide average can hide one slow core.

[BIOS](#bios) · [Linux policy](#policy) · [Loaded clocks](#load) · [Placement](#map) · [Intel PCT](#pct) · [Controlled tests](#test)

<a id="bios"></a>
## 1. Choose a firmware experiment

Record firmware versions and active values. Change one independent control during maintenance. Export every dependent change when switching profiles. Reboot as directed by the vendor. If the new value appears only in pending settings, discard that run.

### Frequency and power

| Observation | Experiment and decision |
|---|---|
| Changing Intel EPB has no effect | With Power Performance Tuning set to OS Controls EPB, check HWP and EPP first. Leave SpeedStep and Hardware P-States unchanged for this test. Hardware chooses frequency within power, thermal and policy limits. |
| Busy cores fall below expectations | Check Turbo Boost or AMD Core Performance Boost and OS boost limits. Compare the same core under light parallelism, all-core load and combined CPU/GPU load. Use separate targets for each. |
| Bursty submissions have long tails | Test latency mode and idle limits independently. On AMD separate Global C-state Control from Data Fabric C-states. Check deep residency, wake latency, workload P99 and idle watts together. |
| EPYC hosts vary at equal power limits | Where available, enable manual Determinism Slider selection. Performance targets consistency across parts. Power lets individual parts exploit the budget. Compare slowest node, spread and aggregate throughput. |

On the sampled Supermicro SYS-822GS-NB3RT BIOS 2.0, Auto maps to Enabled for Latency Optimized Mode. Check the installed revision before treating this change as an experiment.

### Remote reads and cache pressure

Fix CPU, GPU and page placement first. If restoring local buffers solves the problem, keep that placement. For persistent cross-socket traffic, test one option at a time.

- **KTI Prefetch** starts remote reads across UPI earlier. Measure remote latency, link traffic and submission gaps. Speculative reads cost bandwidth.
- **Stale AtoS** changes directory state from A to S on certain reads after snoop responses. Compare shared reads with alternating reads and writes that need exclusive ownership.
- **LLC Dead Line Alloc** can admit lines predicted to see little reuse. Try disabling it for streams displacing hot data. Revert if repeated reads increase memory traffic.
- **Hardware Prefetcher** anticipates access streams. Compare sequential and random access using bandwidth and cache misses per unit of work.

See [Intel platform settings](https://spec.org/cpu2026/flags/Intel-Platform-Settings-EMR-v2.2026-08-11.html) and the [AMD EPYC 9005 guide](https://docs.amd.com/api/khub/documents/HqJLF4VcKZh3WwXP1kNbLA/content). Check Auto behavior by generation. Use SPEC CPU results to select experiments and measure gains on the GPU workload.

<a id="policy"></a>
## 2. Check the policy that actually governs the thread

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

### Isolate EPP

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
## 3. Explain low clocks under performance policy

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

<a id="map"></a>
## 4. Allocate cores and memory per GPU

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

<a id="pct"></a>
## 5. Intel Priority Core Turbo

Intel lists the following PCT limits for each processor. For newer parts look up Max PCT cores and Max PCT core frequency in Intel ARK. The [6767P](https://www.intel.com/content/www/us/en/products/sku/241845/intel-xeon-6767p-processor-336m-cache-2-40-ghz/specifications.html) has the same core count as the 6776P but its specification omits PCT limits.

| Xeon | Cores/socket | Max sockets | Max priority cores/socket | Peak PCT |
|---|---:|---:|---:|---:|
| [6962P](https://www.intel.com/content/www/us/en/products/sku/244339/intel-xeon-6962p-processor-432m-cache-2-70-ghz/specifications.html) | 72 | 2 | 8 | 4.4 GHz |
| [6776P](https://www.intel.com/content/www/us/en/products/sku/243691/intel-xeon-6776p-processor-336m-cache-2-30-ghz/specifications.html) | 64 | 2 | 8 | 4.6 GHz |
| [6774P](https://www.intel.com/content/www/us/en/products/sku/243692/intel-xeon-6774p-processor-336m-cache-2-50-ghz/specifications.html) | 64 | 1 | 8 | 4.6 GHz |

### How the frequency budget reaches a core

**SST-TF (Turbo Frequency)** sets the turbo limits for high- and low-priority cores. Read the high-priority table by core count and instruction mix. The low-priority clip limits the remaining cores. These limits describe what the processor permits under the current profile. Power and temperature still determine how much frequency it can sustain.

**SST-CP (Core Power)** associates physical cores with up to four classes of service (CLOS 0–3). In ordered mode, class 0 has first priority. Proportional mode uses weights. Check each class's frequency bounds and the active priority mode. Both SMT threads share the core's class. A thread that migrates takes on the destination core's policy. [Linux SST guide][sst]

**PCT (Priority Core Turbo)** combines these controls on selected SKUs. With an eight-core first bucket, assigning a ninth high-priority core can move the group to a lower turbo limit. If eight GPUs each need one CPU thread, count the GPUs local to each socket and reserve one physical core per thread there. Leave room for communication on that socket and check its busy clocks after enabling PCT. [Intel PCT technical article, pp. 11–13][intel]

### Check the host

On Supermicro firmware that exposes the control, look under `Advanced → CPU Configuration → Advanced Power Management Configuration → CPU P State Control → PCT Enable`. This field example varies by firmware. Record the original value and partition count. Select `Enabled`, save and reboot. Use `Disabled` for the control run. If absent, consult the OEM for that SKU and leave ordinary Turbo unchanged.

Use the [SST tool][sst] matching the host kernel. Runtime changes may override BIOS placement. If permissions, firmware locks or API compatibility prevent inspection, record the state as unknown.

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

Read the results in order. Substitute local IDs before running the examples.

1. **Profile.** Replace `-l 0` with the active SST-PP level for each domain. Check `speed-select-turbo-freq` there. `disabled` means the profile permits TF but it is off. `unsupported` rules it out at that level. SST-BF redistributes base frequency independently of this check.
2. **Class policy.** Run `core-power info` on one CPU per package or die. Check `clos-enable-status` and `priority-type`. CLOS 0 alone proves nothing when TF or class control is off.
3. **Placement.** Use `get-assoc` to pick two local CPUs in different classes. Match `--cpu` and `-c` to each result. For example, Intel's custom policy sets CLOS 0 to 4600–4600 MHz and CLOS 3 to 800–2500 MHz. These are example bounds. Check `taskset -pc "$tid"` and sample `Bzy_MHz` under load on the selected cores. If the mask spans both classes, pin one thread to a single local core for the comparison. [Intel example, p. 12][intel]

### Allocate priority cores

In [NVIDIA's dual 6776P example][nv], socket 0 has priority CPUs 0, 1, 16, 17, 32, 33, 48 and 49 plus their SMT siblings. Try two priority cores per local GPU for submission threads. Keep background work on separate physical cores and check whether ordinary cores can keep up with input preparation. Derive IDs locally. If firmware locks the map, compare placement alone.

[intel]: https://cdrdv2-public.intel.com/846906/846906_PCT_Technology_Technical_Article_Rev_1_5_1.pdf
[sst]: https://www.kernel.org/doc/html/next/admin-guide/pm/intel-speed-select.html
[nv]: https://docs.nvidia.com/ai-enterprise/planning-resource/optimizing-vm-configuration-ai-inference-blackwell-ultra-hgx/configuring-virtual-machines/

<a id="test"></a>
## 6. Decide what to keep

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

### What the published results establish

- [AMD](https://www.amd.com/en/products/processors/server/epyc/ai/9004-host-cpu-gpu.html) tested two custom EPYC 9554 processors with eight H100s. Raising CPU frequency from 2 to 3 GHz reduced mean Llama 2 7B fine-tuning time from 649.38 to 507.10 seconds. At fixed work this implies about 28% more throughput in that proof of concept.
- [Supermicro and Intel](https://www.supermicro.com/products/brief/product-brief-Supermicro-Intel-PCT-Benefits.pdf) reported 121 and 218 tokens/s of goodput for Qwen3-235B with 100K context on eight B300s. CPU variants and placement enter the comparison. Small latency changes near a service threshold can substantially shift the number of qualifying requests.
- [vLLM PR 43270](https://github.com/vllm-project/vllm/pull/43270) reports 64.4% higher total token throughput on a DGX B300 with PCT already active. Worker and EngineCore placement changed together. The benchmark leaves the independent effect of switching PCT on unmeasured.
