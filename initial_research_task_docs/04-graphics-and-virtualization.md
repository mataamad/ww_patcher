# Graphics and Windows 98 virtualization

## Renderer facts

- The game exposes a software renderer and a Windows Direct3D renderer.
- PCGamingWiki identifies the hardware path as Direct3D 6.
- The retail requirements call for DirectX 7.0a and list cards such as 3dfx Voodoo Banshee, Matrox G200, Nvidia TNT/GeForce, with 16 MB VRAM recommended.
- The game itself is not a Glide title. A Voodoo card is useful because its Windows 98 driver supplies period-correct Direct3D acceleration, not because the game needs Glide.
- The standard game modes are 640×480 and 800×600. Emulating a card capable of higher desktop resolutions does not remove the game's hardcoded choices.
- Ross Ridge's executable patch adds 1280×960 and 1280×1024 by replacing the game's “800×600” hardware selection.

## Recommended environment: 86Box

86Box is the preferred first environment because it emulates period PC hardware and Voodoo devices rather than presenting Windows 98 with a generic modern virtual adapter.

Suggested starting machine:

- Windows 98 Second Edition;
- Intel 440BX-era motherboard;
- Pentium II 300–400 MHz, adjusted downward if the host cannot sustain full emulation speed;
- 128 MB RAM;
- Voodoo 3 3000 as the primary video card;
- Ensoniq AudioPCI or another well-supported Windows 98 sound device;
- DirectX 7.0a;
- 2–8 GB IDE disk image;
- correct 4:3 output scaling.

Start with the retail CD, unpatched, at Direct3D 800×600. Snapshot before applying anything.

## Alternative: DOSBox-X

DOSBox-X can install Windows 98, supplies Voodoo emulation by default, and can use a faster dynamic CPU core after installation. It is more convenient but less representative of a complete period machine than 86Box.

Its Glide pass-through feature is optional and explicitly described as tricky. It is not necessary for this Direct3D game.

## Alternative: qemu-3dfx

The qemu-3dfx project supplies accelerated Windows 98 using QEMU plus 3D API pass-through. It should be considered if 86Box cannot maintain sufficient Pentium II performance on the host.

Advantages:

- host CPU acceleration through KVM/WHPX;
- potentially much faster Windows 98 execution;
- purpose-built retro 3D support.

Costs:

- specialized QEMU build and guest drivers;
- more moving pieces;
- less period-faithful than 86Box.

## Poor fits

- VirtualBox and ordinary VMware configurations do not supply the period-correct Windows 98 Direct3D device this project needs.
- Physical PCI/PCIe GPU pass-through is disproportionate and introduces driver, IOMMU, reset, and host-hardware constraints.
- PCem remains usable but 86Box is the more actively documented continuation for this use case.

## Recommended snapshot matrix

1. `win98-clean` — OS and drivers only.
2. `ww-retail` — retail full install, no patch.
3. `ww-hp100` — Heuristic Park Patch 1.00.
4. `ww-hp100-ross-960` — HP patch plus Ross 1280×960.
5. Optional `ww-gog-hotfix2` — only if testing GOG packaging inside the guest.

Keep save directories separate until compatibility is confirmed in both directions.

User note: I'll just run it on windows 11 directly if we can patch this issue; i only wanted to run the original in an old env to get around the annoying patch