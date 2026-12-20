# CPU performance optimization for GPU workloads

[Chinese edition](CPU-OPTIMIZATION.md) · [Index](README.md)

Start with a slow training step or a missed inference deadline. Trace the delay to a host thread, a memory transfer or a collective, then test one change against the same workload. Use the table below to choose your first measurement.

[Topology](#map) · [Profiling](#trace) · [Training](#train) · [Inference](#serve) · [Communication](#comm) · [Linux](#linux) · [BIOS](#bios) · [PCT](#pct) · [Validation](#test)

| Symptom | First experiment | Interpretation |
|---|---|---|
| Gap before each step | Replay batches from host RAM | Smaller gaps implicate storage, decoding or prefetch |
| GPU stalls with low aggregate CPU use | Sample individual threads | One scheduler can saturate a core |
| Poor scaling | Align collective entry times | A late rank can stall peers |
| Slow only in containers | Compare CPU sets and quotas | A large CPU set can still be throttled |
| Outlier nodes | Compare active settings, clocks, power and topology | Retest one difference at a time |

```text
CPU   [prepare n] [submit n] [prepare n+1 ........] [submit n+1]
GPU               [copy n][compute n] [idle ......] [copy n+1]
```

Only waits on the critical path extend completion time. When compute already hides input preparation, extra loader threads may compete with communication.

<a id="map"></a>
## 1. Map the machine from inside the job

Run the inspection commands in Bash inside the Linux job. Examples assume NVIDIA GPUs. Use a separate test allocation for launch examples, substitute your own scripts and verify flags against installed versions. Match devices across host and container by UUID or PCI address. Record each local rank's GPU, NIC, NUMA node and allowed CPUs.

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

Count distinct socket/core pairs. Check `thread_siblings_list` for SMT siblings. NIC node -1 means unknown. `SYS` crosses a NUMA interconnect and `PIX` traverses at most one PCIe bridge. NVLink connectivity between GPUs says little about NIC locality.

```text
Example HGX
socket 0   NUMA 0   GPU 0–3   local NICs
socket 1   NUMA 1   GPU 4–7   local NICs
```

With 64 physical cores per socket, reserve eight for shared services and divide 56 among four ranks. Each gets up to 14 cores including loading and communication. A single socket with eight GPUs gives seven each. Recalculate from the job allocation.

On [Grace platforms][grace], GB200 and GB300 trays connect CPUs and GPUs via NVLink-C2C. GPU memory can appear as NUMA nodes without CPUs. Locate Grace CPUs by their CPU lists and use GPU topology for proximity.

[grace]: https://docs.nvidia.com/dccpu/grace-perf-tuning-guide/system.html

<a id="trace"></a>
## 2. Locate the stall

Find the worker PID with `nvidia-smi`. Replace 12345 and sample in the same PID namespace.

```bash
pid=12345
taskset -apc "$pid"
ps -L -p "$pid" -o tid,psr,pcpu,comm
numastat -p "$pid"
pidstat -t -u -w -p "$pid" 1 10
perf stat -e task-clock,context-switches,cpu-migrations -p "$pid" -- sleep 10
```

`PSR` identifies the last CPU used. Compare each thread's allowed list with observed placement. For frequent migrations try a narrower local set. `numastat` reports page residency. Measure access cost separately.

Inside a cgroup v2 job verify the mount path and compare counters before and after load.

```bash
cg=/sys/fs/cgroup$(awk -F: '$1=="0"{print $3}' "/proc/$pid/cgroup")
for f in cpu.max cpu.stat cpuset.cpus.effective cpuset.mems.effective; do
    if test -r "$cg/$f"; then echo "$f"; cat "$cg/$f"; fi
done
```

A `cpu.max` of `400000 100000` gives the group four CPUs of time on average. Rising `nr_throttled` warrants checking parent limits and concurrency. Review Docker options, Enroot/Pyxis job allocations or Kubernetes Pod limits and verify inside the container.

Use Nsight Systems on a short reproducible run. Replace `python train.py` with the workload and inspect steady state.

```bash
nsys profile --trace=cuda,nvtx,osrt --sample=none -o "trace-$$" python train.py
```

Trace gaps back to submission, copies and synchronization. If kernels are queued, check stream dependencies first. [NVIDIA's llama.cpp analysis][ns] separates sampling and graph preparation between tokens from kernel launch gaps. Time production runs without profiling.

[ns]: https://developer.nvidia.com/blog/optimizing-llama-cpp-ai-inference-with-cuda-graphs/

<a id="train"></a>
## 3. Training throughput

How much of a step does the input pipeline cost? Run the same forward pass, backward pass and collectives with three sources. Keep shapes, precision and batch size constant. After warmup, record samples per second, median step time and the slowest rank's P95.

| Source | What a slowdown suggests |
|---|---|
| Replay a batch in GPU memory | Establish the compute and communication reference. |
| Replay prepared batches from host RAM | Inspect host-to-device transfers, page placement and synchronization. |
| Restore the real dataset | Time storage reads, tokenization, image decoding and augmentation separately. |

**Size the loader pool across all ranks.** Sweep `num_workers` through 0, 2 and 4 per rank. Eight DDP ranks with four workers each launch 32 loader processes. A `prefetch_factor` of two allows up to 64 prefetched batches. Watch RAM and `/dev/shm`. Test `pin_memory=True` and `.to(device, non_blocking=True)` separately. Look for overlap on the GPU timeline.

For an eight-GPU DDP script that selects its device by `LOCAL_RANK`, compare two launches with identical sample order and global batch size. Check support in your installed PyTorch version. Start with one OpenMP thread to limit contention.

```bash
torchrun --help | grep -i numa
OMP_NUM_THREADS=1 torchrun --standalone --nproc-per-node=8 train.py
OMP_NUM_THREADS=1 torchrun --standalone --nproc-per-node=8 --numa-binding=node train.py
```

Inspect actual worker placement after each launch. See [PyTorch data loading](https://docs.pytorch.org/tutorials/intermediate/intermediate_data_loading_tutorial.html) and [NUMA binding](https://docs.pytorch.org/docs/stable/distributed/elastic/numa.html).

**Megatron and NeMo.** Compare mock and real inputs at fixed sequence length, microbatch size, gradient accumulation and tensor, pipeline and data parallel degrees. Use PyTorch Profiler ranges around batch fetch, forward, backward and communication. Report validation, checkpointing and pipeline fill separately. For multimodal inputs fix resolution and frame count.

<a id="serve"></a>
## 4. Inference latency

Replay one request trace at a fixed arrival rate, concurrency cap, length distribution and cache hit rate. Track total tokens per second and goodput under an explicit latency objective.

- If time to first token (TTFT) rises, split the delay into queueing, tokenization, scheduling and prefill.
- If time per output token (TPOT) varies, inspect sampling, scheduler contention and gaps in GPU submission.

In [vLLM](https://docs.vllm.ai/en/stable/configuration/optimization/), leave physical cores for EngineCore and the API server. Compare observed defaults with explicit NUMA placement and [priority cores](#pct) at fixed parallelism.

For [SGLang](https://docs.sglang.io/docs/get-started/quickstart), compare text requests with equivalent token IDs where supported. Hold scheduling and model settings fixed and inspect the tokenizer queue. For [TensorRT-LLM on Triton](https://docs.nvidia.com/deeplearning/triton-inference-server/user-guide/docs/tensorrtllm_backend/README.html), compare the core model with the complete serving pipeline and account for batching, queues and pre/postprocessing.

<a id="comm"></a>
## 5. Diagnose a slow collective

Start with a local eight-GPU run of nccl-tests. Adjust the path and message sizes. Use verbose initialization once, then measure with logging off.

```bash
NCCL_DEBUG=INFO NCCL_DEBUG_SUBSYS=INIT,GRAPH,NET \
  ./build/all_reduce_perf -b 8M -e 256M -f 2 -g 8
./build/all_reduce_perf -b 8M -e 256M -f 2 -g 8
```

Record `algbw`, `busbw` and validation errors by size. A local NVLink test leaves the network untested. On two allocated nodes launch an MPI-enabled build with eight ranks per host and `-g 1` per rank. Check which NIC and transport NCCL selected and whether it used GPUDirect RDMA. For MoE, also test AllToAll at representative sizes.

Use `srun --cpu-bind=verbose` or `mpirun --report-bindings` with the workload. Give one launcher responsibility for placement. Inspect thread affinity after all workers have started. [NCCL](https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/troubleshooting/performance_and_tuning.html) intersects inherited CPU affinity with GPU locality and retains inherited affinity for an empty intersection. If the masks conflict, try `NCCL_IGNORE_CPU_AFFINITY=1` for one run and restore the environment.

When benchmarks look healthy, align rank timelines. Find the last rank to enter the collective and check input delays and compute overlap there.

<a id="linux"></a>
## 6. Test Linux policies under load

```bash
mpstat -P ALL 1 5
cpupower frequency-info
grep -H . /sys/devices/system/cpu/cpufreq/policy0/{scaling_driver,scaling_governor,energy_performance_preference}
turbostat --quiet --interval 1 --num_iterations 5
grep -Ei 'mlx5|nvidia' /proc/interrupts
```

Check each policy group. Drivers expose different files. Where supported and permitted, correlate busy MHz and idle residency with package power and temperature. Check cooling and power caps first if sustained clocks fall.

- P-states govern active performance. C-states govern idle depth. Identify `intel_pstate`, `amd_pstate` or the actual driver. Treat EPP and EPB as preferences. Test frequency policy and wake latency independently. Track power and restore previous settings.
- Try `taskset -c 2-5 ./app`, then `numactl --physcpubind=2-5 --preferred=0 ./app` with valid local IDs. Bind before buffer initialization and keep first-touch placement consistent.
- Compare interrupt samples. Move a critical thread away from a busy IRQ before reserving cores. Check irqbalance. Test huge pages for address translation pressure and watch compaction stalls. Pinning pages for DMA serves a different purpose.

<a id="bios"></a>
## 7. Select hardware and firmware settings

For serial dispatch compare sustained single-core rates. For concurrent decoding compare available cores and cache. For CPU offload measure populated memory channels, bandwidth, PCIe width and slot placement. Hold the GPU stack and input constant. SPEC CPU recipes suggest experiments. Measure results on the intended GPU workload.

| Control | Experiment |
|---|---|
| Intel SNC, AMD NPS | Start with SNC off or NPS1 with L3 Cache as NUMA Domain off for one domain per socket. For multiple instances try finer domains, rebind and measure remote traffic and bandwidth. |
| AMD CCD, IOD and Data Fabric | Compare sharing a CCD cache with spreading threads. Trace traffic to the I/O die and NIC. Check CPPC and Preferred Cores when investigating scheduling preferences. |
| Turbo, Core Performance Boost | Compare power and sustained clocks. On AMD measure variation across nodes under performance and power determinism. |
| SMT and Hyper-Threading | Keep physical cores fixed. Add sibling threads and measure contention and throughput. |
| EPB, latency and cache policy | Identify OS or BIOS control. Vary KTI Prefetch, LLC Dead Line Alloc and Stale AtoS separately. Track bandwidth, misses and latency. |
| VMX and SVM | Check virtualization dependencies before disabling either feature. |

Save original values. Change one setting during maintenance. After reboot verify active firmware values, OS topology and application performance separately. If pending and active differ, record versions, tasks and differences before drawing performance conclusions. Repeat the checks after rollback. See the [AMD EPYC 9005 guide](https://docs.amd.com/api/khub/documents/HqJLF4VcKZh3WwXP1kNbLA/content).

<a id="pct"></a>
## 8. Intel Priority Core Turbo

Intel lists the following PCT limits for each processor. For newer parts look up Max PCT cores and Max PCT core frequency in Intel ARK. The [6767P](https://www.intel.com/content/www/us/en/products/sku/241845/intel-xeon-6767p-processor-336m-cache-2-40-ghz/specifications.html) has the same core count as the 6776P but its specification omits PCT limits.

| Xeon | Cores/socket | Max sockets | Max priority cores/socket | Peak PCT |
|---|---:|---:|---:|---:|
| [6962P](https://www.intel.com/content/www/us/en/products/sku/244339/intel-xeon-6962p-processor-432m-cache-2-70-ghz/specifications.html) | 72 | 2 | 8 | 4.4 GHz |
| [6776P](https://www.intel.com/content/www/us/en/products/sku/243691/intel-xeon-6776p-processor-336m-cache-2-30-ghz/specifications.html) | 64 | 2 | 8 | 4.6 GHz |
| [6774P](https://www.intel.com/content/www/us/en/products/sku/243692/intel-xeon-6774p-processor-336m-cache-2-50-ghz/specifications.html) | 64 | 1 | 8 | 4.6 GHz |

[Intel][intel] uses SST-TF for turbo distribution and SST-CP classes of service (CLOS) for priority. Lower clocks on other cores may slow loaders or communication. Measure the full workload. SST-PP defines performance profiles and SST-BF allocates base frequency. Neither establishes PCT activation.

### Check the host

On Supermicro firmware that exposes the control, look under `Advanced → CPU Configuration → Advanced Power Management Configuration → CPU P State Control → PCT Enable`. This field example varies by firmware. Record the original value and partition count. Select `Enabled`, save and reboot. Use `Disabled` for the control run. If absent, consult the OEM for that SKU and leave ordinary Turbo unchanged.

Use the [SST tool][sst] matching the host kernel. Runtime changes may override BIOS placement. If permissions, firmware locks or API compatibility prevent inspection, record the state as unknown.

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

Repeat the last query for the actual CPU and class IDs. Match class frequency limits to the SST-TF enable state on each socket. Group SMT siblings by physical core. Confirm busy clocks under load. A single sample above 4 GHz or an eight-core capability label cannot identify the active priority set.

### Place eight inference workers

[NVIDIA's dual 6776P example][nv] has four partitions per socket with two priority cores each. The following layout assumes visible GPUs 0–3 on node 0 and 4–7 on node 1. Substitute verified physical core representatives, set `MODEL` to a local model path and check `vllm serve --help=all`. Strict memory binding requires enough RAM per node, especially with CPU offload.

```bash
vllm serve "${MODEL:?set MODEL}" --tensor-parallel-size 8 \
  --numa-bind --numa-bind-nodes 0 0 0 0 1 1 1 1 \
  --numa-bind-cpus 0-1 16-17 32-33 48-49 64-65 80-81 96-97 112-113
```

Check the CPU list for each worker after launch. For VMs verify vCPU placement on the host. If EngineCore or input threads queue up, retest with a wider local set.

[intel]: https://cdrdv2-public.intel.com/846906/846906_PCT_Technology_Technical_Article_Rev_1_5_1.pdf
[sst]: https://www.kernel.org/doc/html/next/admin-guide/pm/intel-speed-select.html
[nv]: https://docs.nvidia.com/ai-enterprise/planning-resource/optimizing-vm-configuration-ai-inference-blackwell-ultra-hgx/configuring-virtual-machines/

<a id="test"></a>
## 9. Decide what to keep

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
