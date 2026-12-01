# Third-party notices

The addon embeds these WoW libraries for its minimap button. They are embedded **unmodified** under
`addon/Wayledger/Libs/`. Wayledger's MIT license does not cover them.

Source of all four files: LibDBIcon-1.0 release v12.1.2,
https://www.wowace.com/projects/libdbicon-1-0/files/9278071/download (`LibDBIcon-1.0-v12.1.2.zip`).

| Library | Path | Version | License as stated (checked 2026-12-01) |
|---|---|---|---|
| LibStub | `addon/Wayledger/Libs/LibStub/LibStub.lua` | from LibDBIcon v12.1.2 | Public domain (stated in the file) |
| CallbackHandler-1.0 | `addon/Wayledger/Libs/CallbackHandler-1.0/CallbackHandler-1.0.lua` | from LibDBIcon v12.1.2 | Ace3 BSD-style |
| LibDataBroker-1.1 | `addon/Wayledger/Libs/LibDataBroker-1.1/LibDataBroker-1.1.lua` | minor 4 | "All Rights Reserved" on WowAce; no license file in https://github.com/tekkub/libdatabroker-1-1 |
| LibDBIcon-1.0 | `addon/Wayledger/Libs/LibDBIcon-1.0/LibDBIcon-1.0.lua` | v12.1.2 (minor 57) | "Ace3 Style BSD" on the WowAce project page, but `X-License: All Rights Reserved` in its own .toc |

sha256 of the embedded files:

```
f93f7dfbd280c0f8e0328bb194faa6db541c3c50b3d4d37eb064c816f0ec5576  LibStub/LibStub.lua
84a15af505e728ac5e5eb6a8eaba8989d1131d5f8ba14d11abcfe4ce086de3c1  CallbackHandler-1.0/CallbackHandler-1.0.lua
f3d4758f2060215492c9764b1d7dc2a336826d4cd253cd54ff9ff7c6d78f04e2  LibDataBroker-1.1/LibDataBroker-1.1.lua
cafa823dfb9f216eb476af4bcd2fad4c25c718f39b7565fa1c924dbebac41f91  LibDBIcon-1.0/LibDBIcon-1.0.lua
```
