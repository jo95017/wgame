# Raspberry Pi 5: no landscape or vehicles

GitHub issue #1. Interface, objective ring and Tab markers draw; the
terrain, scenery and vehicles (every lit, opaque mesh) do not. Not a
frame-rate problem.

## Known

- Pi 500, Raspberry Pi OS on Debian 12 (Bookworm), kernel 6.12.
- GPU: V3D 7.1.10.2, Vulkan backend, Mesa 24.2.8 (`24.2.8-1~bpo12+rpt5`).
- Bevy picks **"Some GPU preprocessing are limited"**: mesh data is
  prepared by compute shaders and drawn with indirect draws, without GPU
  culling. It does so because the Pi has fewer than 12 storage textures
  per shader stage (it has fewer than 5: SSAO is refused).
- The Pi's log holds no errors or validation messages.
- On the Mac, capping storage textures at 4 (so Bevy picks the same mode)
  draws everything. The mode works in itself; the Pi's driver is the
  suspect.
- On the Mac, `PbrPlugin { use_gpu_instance_buffer_builder: false }` alone
  draws nothing opaque (only smoke), the Pi's symptom: the binned phases
  still expect GPU-built data. Not a fix.
- `WGPU_SETTINGS_PRIO=webgl2` forces full CPU preprocessing and draws
  everything on the Mac. Tried once on the Pi, but its log still said
  "limited", so the variable did not reach the game: the test is still
  to do.

## Steps

1. [ ] On the Pi, run the game with `WGPU_SETTINGS_PRIO=webgl2` set and
   confirm the log says "Falling back to CPU preprocessing". Pass: the
   landscape appears. Also note whether the smoke column was visible in
   the failing runs.
2. [ ] If step 1 passes, make `--low` choose CPU preprocessing the way
   webgl2 limits do, and release.
3. [ ] If step 1 fails, the fault is outside preprocessing: try the GL
   backend (`WGPU_BACKEND=gl`).
