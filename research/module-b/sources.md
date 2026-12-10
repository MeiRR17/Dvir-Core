# B01 source register — interim audit
Audit date: 2026-12-11. Basis: immutable Astra module B candidate matrix. GitHub connector commit and pinned README reads; name search is not canonical identity proof. No installation or code adoption. Release tags and commit dates not yet verified; B01 remains open.

## Pinned documentation
| Lead | Immutable README | README blob | Observed evidence |
|---|---|---|---|
| AeroSpace | [nikitabobko/AeroSpace](https://github.com/nikitabobko/AeroSpace/blob/381b3e2b6436024636138a3df11d2922860b1830/README.md) | `24bb955cdc94d38bbb3ddf7981975ff8092e0219` | Own virtual workspace emulation; no SIP disable claimed. |
| AltTab | [lwouis/alt-tab-macos](https://github.com/lwouis/alt-tab-macos/blob/9daadcac5eab7fd606a128a15cc8fd47be834678/README.md) | `5d7f95b98755f3137247e4b1a7775e98eff70c85` | Window switcher; README primarily SVG. |
| Hammerspoon | [Hammerspoon/hammerspoon](https://github.com/Hammerspoon/hammerspoon/blob/f3928953b584a91ed74d0402ddd6dfb2f9b97629/README.md) | `6373982664eda2e6d931d424bc4c91edbdc29470` | README explicitly says v1 currently unmaintained. |
| GitHub CLI | [cli/cli](https://github.com/cli/cli/blob/402901daf95f1035868ff9b3ca73ed4e5a9c9e5c/README.md) | `e2d5ae54e7d03ea4268e2536ecd9cf3a08efdf47` | Official CLI identity; README includes September 2026 signing notice. |
| Vibe Kanban | [BloopAI/vibe-kanban](https://github.com/BloopAI/vibe-kanban/blob/09576b3e6589abe3ee11d090fc1abd506bc39272/README.md) | `e4752cf31813091f71f11d6a6e83a933c0a21d76` | README explicitly announces sunsetting. |
| Wave Terminal | [wavetermdev/waveterm](https://github.com/wavetermdev/waveterm/blob/2c128dd47baf4cf2a38153da4d2504c3720832bd/README.md) | `4ead9e87f2c554f1f82b323f24c943b161dc6695` | README describes BYO API keys and durable SSH; not approved provider path. |
| Tab Session Manager | [sienori/Tab-Session-Manager](https://github.com/sienori/Tab-Session-Manager/blob/113b272d6b5a2159f50181d1771163c20381ad6c/README.md) | `0cc5546c162d7d1ac6012bb92750e14e3ade1f52` | README describes automatic tab/window saving and restoration. |

## Holds — candidate identity or revision unresolved
| Lead | Search evidence / blocker |
|---|---|
| Spacewalker | code-lukas/Spacewalker; zodoczi/Spacewalker-LNA |
| EDN | edn-format/edn; go-edn/edn; yuhuan-wu/EDN |
| Rooms | saragordic/rooms; Aerolab/rooms; thenrich/rooms |
| Bunch | ttscoff/bunch master ref returned 422; branch unresolved |
| yabai | koekeishiya/yabai master commit fetch failed |
| AgentMux | agentmuxai/agentmux; markuswondrak/AgentMux; controlLogix/agentmux |
| Paradev | ParadevAI/Paradev; PIHC-Team/ParaDev |
| cmux | manaflow-ai/cmux; soheilhy/cmux; craigsc/cmux |
| Band Side Panel | no name-search results |
| Teebe | klein-t/teebe; unrelated similarly named results |
| RepoRanger | reporanger/ranger; reporanger/superpowers; pournasserian/RepoRangerTemp |
| WorktreeManager | pibahamondesw/WorktreeManager; TakumiHendricksDev/worktreemanager; xhs202611-jeff/worktreeManager |
| Milu | yuejia/Milu; AI4Bharat/MILU; christophmschaefer/miluphcuda |
| Trees | nvim-treesitter/nvim-treesitter; ds4e/trees; DS3001/trees |
| SnapTabs | threatner/SnapTabs; mikewaltonui/snaptabs |
| Circa | NetManAIOps/CIRCA; andyfischer/circa; claytonjn/hass-circadian_lighting |

All holds require purpose verification against upstream documentation, then commit and release/maintenance evidence. No similarly named project is substituted. Pinned README claims are documentation evidence, not inspected implementation or compatibility results. Next: resolve display-related candidates first for B03/B05; verify release metadata for pinned entries. No B01 completion claim.

## Display and recovery follow-up — 2026-12-11
Pinned README blobs matched the initial discovery reads. Commit dates are connector metadata, not release dates. These are documentation claims, not runtime verification.

| Lead | Pinned upstream README | Commit date | Blob | Decision input |
|---|---|---|---|---|
| SpaceNamer | [AlexanderCollins/spacenamer](https://github.com/AlexanderCollins/spacenamer/blob/c15da1daa11a6f08922c681becbb4880f2c73630/README.md) | 2026-11-03 | `b1d63a20e473aa8c78551ca69612cbacb7d7b5f8` | macOS 13+, names tied to Space, Mission Control overlay behavior, SIP on claimed |
| DeskJig | [HumidResearch/deskjig](https://github.com/HumidResearch/deskjig/blob/2223a38527568faaf237962c102ef86cd115ffc5/README.md) | 2026-11-16 | `9fd40f61e6ce6255bd8706a6f28f25f6a7d0b6df` | Per-monitor layout, missing displays unassigned, restore raises/unminimizes windows |
| SpacePigeon | [louivers/spacepigeon](https://github.com/louivers/spacepigeon/blob/b6175efc29938a36279c4da47fe40a150c749dce/README.md) | 2026-10-28 | `4e6b9c6e7a904285bfd2a2c5d164028ae7a2514e` | Hammerspoon-based; moving already open apps instead of reopening requires macOS 26.4+ |
| Spaceman | [Jaysce/Spaceman](https://github.com/Jaysce/Spaceman/blob/a7d74a2947e9e72008cd5547a0fadd85efd4d924/README.md) | 2026-02-06 | `ca34ae1a8823b32a08a8e0712c39abec8107b57c` | macOS 15+, multiple displays, names up to three characters |
| Rename Spaces | [dado3212/spaces-renamer](https://github.com/dado3212/spaces-renamer/blob/db9761ff0c9debf93c0556fdb8ac27f5c2421803/README.md) | 2026-11-12 | `5a6d883534583293c6ad52cf66314bd6fd6b3a27` | Plugin loaded into Mission Control drawing process; reject injection mechanism |
| Restore Spaces | [tplobo/restore-spaces](https://github.com/tplobo/restore-spaces/blob/24cfdb94126587dbb1aaac7ada944543e6164736/README.md) | 2026-11-27 | `718d00d0e8b517eaf5d0e0dab699c79c69a5ee61` | Hammerspoon 1.1.1+, cycles every Space to save state; intrusive baseline risk |
| SpaceKeeper | [shuistyle/SpaceKeeper](https://github.com/shuistyle/SpaceKeeper/blob/7428947624e992946557069d5c31acb7d6d28af1/README.md) | 2026-11-07 | `ef64cf5a0f0c357810ee772eeb28def811edfc4d` | Double-click rename, UUID persistence claimed; macOS 26+ excludes target 15 |
| Open Contexts | [zshnb/open-contexts](https://github.com/zshnb/open-contexts/blob/d5d5b594607d396edab9e9e47a81e46dff19a809/README.md) | 2026-11-21 | `54b725bd93062733374d60016d2300283d8cee9f` | Persistent window groups and sidebar; window switcher not native Space identity |

Spacewalker: code-lukas/Spacewalker README identifies an ML annotation framework, not a macOS desktop manager; exclude that candidate only. Intended lead remains unresolved. yabai connector fetch still failed. No release or license verification yet. No adoption authorized.
