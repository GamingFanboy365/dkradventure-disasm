# Lua scripting API

The engine embeds **Lua 5.0** (compiled with `float` numbers). Level
scripts (`Worlds/<World>/<World>Script.lua`, `Mission1/*.lua`,
`Worlds/Generic/GameLib.lua`) drive the demo through the libraries below.
They were recovered from the `luaL_reg` tables in `.rdata`
(`tools/disasm.py` → `asm/lua_bindings.csv`).

Each engine library is registered by `LuaRegister_<Lib>`. Every entry
becomes a closure around `LuaDispatch_<Lib>`, which reads its upvalue
index and calls the handler from the table.

✔ = called by at least one script shipped on the disc. Unmarked bindings are never used by the demo.

Scripts on the disc use **28 of 165** engine bindings (library functions and object methods).

Script objects (`Vehicle`, `Agent`, `Trigger`) use a second mechanism.
Each class has a table of 16-byte entries (name, member-function
pointer), which C++ static initialisers fill in at startup.
`LuaClass_<Class>__thunk` checks that a method was called with `self`
(`obj:Method()`, not `obj.Method()`), then calls through the table.
Methods shared by all three classes (radar and position helpers) live
in the common proxy base and are named `Lua_ObjectProxy_*`. The
`Player` object in scripts is an `Agent`. Method usage is matched by `:Method`, so a ✔ means some script calls a method of that name on some object.

Behind each script name is a C++ class, named by the handlers' own error strings (`Class::Method: ...`):

| Script name | C++ class |
|---|---|
| `Game` | `cGameModule` |
| `HUD` | `cHUDModule` |
| `Mission` | `cMissionModule` |
| `Ruler` | `cRulerModule` |
| `Cutscene` | `cCutsceneModule` |
| `Agent` | `cAgentProxy` |
| `Vehicle` | `cVehicleProxy` |
| `Trigger` | `cTriggerProxy` |

## Debug  (5 functions)

| Function | Handler | Address | Used |
|---|---|---|---|
| `Debug.BreakPoint` | `Lua_Debug_BreakPoint` | `000AEE40` |  |
| `Debug.CoroutinesCreated` | `Lua_Debug_CoroutinesCreated` | `000B0A40` | ✔ |
| `Debug.DrawSphere` | `Lua_Debug_DrawSphere` | `000B34A0` |  |
| `Debug.DumpObjectTable` | `Lua_Debug_DumpObjectTable` | `000AEE50` |  |
| `Debug.TestCreation` | `Lua_Debug_TestCreation` | `000B6480` |  |

## Game  (24 functions)

| Function | Handler | Address | Used |
|---|---|---|---|
| `Game.DoesNodeExist` | `Lua_Game_DoesNodeExist` | `000B0AE0` |  |
| `Game.GetGameTime` | `Lua_Game_GetGameTime` | `000B0C30` | ✔ |
| `Game.GetDayNumber` | `Lua_Game_GetDayNumber` | `000B0BF0` |  |
| `Game.GetRaceConfigSetup` | `Lua_Game_GetRaceConfigSetup` | `000AEF20` | ✔ |
| `Game.GetTime` | `Lua_Game_GetTime` | `000B0C70` | ✔ |
| `Game.GetTimeCycle` | `Lua_Game_GetTimeCycle` | `000B0CC0` |  |
| `Game.GetTimeUpdateRate` | `Lua_Game_GetTimeUpdateRate` | `000B0D00` |  |
| `Game.IsAnyKeyPressed` | `Lua_Game_IsAnyKeyPressed` | `000B37B0` | ✔ |
| `Game.IsConfigKeyPressed` | `Lua_Game_IsConfigKeyPressed` | `000B36A0` | ✔ |
| `Game.IsRightStickPressed` | `Lua_Game_IsRightStickPressed` | `000B3730` | ✔ |
| `Game.SetGameTime` | `Lua_Game_SetGameTime` | `000B0E00` | ✔ |
| `Game.ResetCamera` | `Lua_Game_ResetCamera` | `000B0D40` |  |
| `Game.SetTimeCycle` | `Lua_Game_SetTimeCycle` | `000B0E70` | ✔ |
| `Game.SetTimeUpdateRate` | `Lua_Game_SetTimeUpdateRate` | `000B0EF0` | ✔ |
| `Game.SetDayNumber` | `Lua_Game_SetDayNumber` | `000B0F60` |  |
| `Game.StartWeaponShopScreen` | `Lua_Game_StartWeaponShopScreen` | `000B3560` |  |
| `Game.StartRaceConfigScreen` | `Lua_Game_StartRaceConfigScreen` | `000B35F0` |  |
| `Game.StopRaceConfigScreen` | `Lua_Game_StopRaceConfigScreen` | `000AEEF0` |  |
| `Game.UseVehicles` | `Lua_Game_UseVehicles` | `000AEE70` |  |
| `Game.GetPOILevel` | `Lua_Game_GetPOILevel` | `000B0FE0` |  |
| `Game.SetPOILevel` | `Lua_Game_SetPOILevel` | `000B10B0` |  |
| `Game.MultiPlayerGame` | `Lua_Game_MultiPlayerGame` | `000B1190` |  |
| `Game.SetupDiddySplash` | `Lua_Game_SetupDiddySplash` | `000B35D0` | ✔ |
| `Game.SetupDiddyOverlays` | `Lua_Game_SetupDiddyOverlays` | `000B35B0` | ✔ |

## HUD  (9 functions)

| Function | Handler | Address | Used |
|---|---|---|---|
| `HUD.CreateKeyLocation` | `Lua_HUD_CreateKeyLocation` | `000B38C0` |  |
| `HUD.DebugMessage` | `Lua_HUD_DebugMessage` | `000B3A40` | ✔ |
| `HUD.DeleteKeyLocation` | `Lua_HUD_DeleteKeyLocation` | `000B3C50` |  |
| `HUD.FadeIn` | `Lua_HUD_FadeIn` | `000B3D10` | ✔ |
| `HUD.FadeOut` | `Lua_HUD_FadeOut` | `000B3E10` | ✔ |
| `HUD.FlashKeyLocation` | `Lua_HUD_FlashKeyLocation` | `000B3F10` |  |
| `HUD.FlashKeyLocationFor` | `Lua_HUD_FlashKeyLocationFor` | `000B4010` |  |
| `HUD.GetFadeStatus` | `Lua_HUD_GetFadeStatus` | `000B4100` | ✔ |
| `HUD.SetMovieBars` | `Lua_HUD_SetMovieBars` | `000B4170` |  |

## Ruler  (9 functions)

| Function | Handler | Address | Used |
|---|---|---|---|
| `Ruler.Dist` | `Lua_Ruler_Dist` | `000AF040` |  |
| `Ruler.DistNoY` | `Lua_Ruler_DistNoY` | `000AF0F0` |  |
| `Ruler.DistSq` | `Lua_Ruler_DistSq` | `000AF1A0` |  |
| `Ruler.DistSqNoY` | `Lua_Ruler_DistSqNoY` | `000AF260` |  |
| `Ruler.HeightDiff` | `Lua_Ruler_HeightDiff` | `000AF320` |  |
| `Ruler.IsBehind` | `Lua_Ruler_IsBehind` | `000B11D0` |  |
| `Ruler.IsInFront` | `Lua_Ruler_IsInFront` | `000B12F0` |  |
| `Ruler.IsLeftOf` | `Lua_Ruler_IsLeftOf` | `000B1410` |  |
| `Ruler.IsRightOf` | `Lua_Ruler_IsRightOf` | `000B1530` |  |

## Sound  (6 functions)

| Function | Handler | Address | Used |
|---|---|---|---|
| `Sound.MusicStart` | `Lua_Sound_MusicStart` | `000B1650` | ✔ |
| `Sound.MusicStop` | `Lua_Sound_MusicStop` | `000B16C0` |  |
| `Sound.MusicFadeIn` | `Lua_Sound_MusicFadeIn` | `000B1700` |  |
| `Sound.MusicFadeOut` | `Lua_Sound_MusicFadeOut` | `000B17A0` |  |
| `Sound.MusicSetVolume` | `Lua_Sound_MusicSetVolume` | `000B1840` |  |
| `Sound.AmbientSetVolume` | `Lua_Sound_AmbientSetVolume` | `000B1910` |  |

## Mission  (6 functions)

| Function | Handler | Address | Used |
|---|---|---|---|
| `Mission.Active` | `Lua_Mission_Active` | `000B19B0` |  |
| `Mission.Fail` | `Lua_Mission_Fail` | `000B1A10` |  |
| `Mission.MakeAvailable` | `Lua_Mission_MakeAvailable` | `000B1A40` |  |
| `Mission.MakeUnavailable` | `Lua_Mission_MakeUnavailable` | `000B1A90` |  |
| `Mission.StartMission` | `Lua_Mission_StartMission` | `000B1AE0` |  |
| `Mission.Success` | `Lua_Mission_Success` | `000B1B20` | ✔ |

## Viewport  (4 functions)

| Function | Handler | Address | Used |
|---|---|---|---|
| `Viewport.IsViewportBlending` | `Lua_Viewport_IsViewportBlending` | `000B1B50` | ✔ |
| `Viewport.DisplayViewport` | `Lua_Viewport_DisplayViewport` | `000B1BD0` |  |
| `Viewport.DisplaySplashScreen` | `Lua_Viewport_DisplaySplashScreen` | `000B4210` |  |
| `Viewport.RemoveSplashScreen` | `Lua_Viewport_RemoveSplashScreen` | `000B1C30` |  |

## Cutscene  (2 functions)

| Function | Handler | Address | Used |
|---|---|---|---|
| `Cutscene.End` | `Lua_Cutscene_End` | `000AF3C0` |  |
| `Cutscene.Start` | `Lua_Cutscene_Start` | `000AF3E0` |  |

## Camera  (20 functions)

| Function | Handler | Address | Used |
|---|---|---|---|
| `Camera.Activate` | `Lua_Camera_Activate` | `000AF420` | ✔ |
| `Camera.AddSubject` | `Lua_Camera_AddSubject` | `000B1CB0` |  |
| `Camera.RemoveSubject` | `Lua_Camera_RemoveSubject` | `000B1D00` |  |
| `Camera.LookAtSubject` | `Lua_Camera_LookAtSubject` | `000AF4C0` |  |
| `Camera.LookAtPoint` | `Lua_Camera_LookAtPoint` | `000B1D70` |  |
| `Camera.LookAttached` | `Lua_Camera_LookAttached` | `000AF540` |  |
| `Camera.LookFixed` | `Lua_Camera_LookFixed` | `000AF570` |  |
| `Camera.LookMatrix` | `Lua_Camera_LookMatrix` | `000B1E50` |  |
| `Camera.SetPosFixed` | `Lua_Camera_SetPosFixed` | `000B1F90` | ✔ |
| `Camera.SetPosAttached` | `Lua_Camera_SetPosAttached` | `000AF5F0` |  |
| `Camera.SetPosOffset` | `Lua_Camera_SetPosOffset` | `000AF640` |  |
| `Camera.SetToCamNode` | `Lua_Camera_SetToCamNode` | `000AF7C0` | ✔ |
| `Camera.SetZoomFixed` | `Lua_Camera_SetZoomFixed` | `000AF850` |  |
| `Camera.SetZoomFramed` | `Lua_Camera_SetZoomFramed` | `000AF8A0` |  |
| `Camera.SetZoomLimits` | `Lua_Camera_SetZoomLimits` | `000AF8F0` |  |
| `Camera.SetFocus` | `Lua_Camera_SetFocus` | `000AF9A0` |  |
| `Camera.SetDepthOfField` | `Lua_Camera_SetDepthOfField` | `000AFA40` |  |
| `Camera.SetClip` | `Lua_Camera_SetClip` | `000AFC20` |  |
| `Camera.SetHumanise` | `Lua_Camera_SetHumanise` | `000AFA80` |  |
| `Camera.SetJitter` | `Lua_Camera_SetJitter` | `000AFD40` |  |

## Vehicle  (28 methods)

| Function | Handler | Address | Used |
|---|---|---|---|
| `Vehicle:FlashFor` | `Lua_ObjectProxy_FlashFor` | `000A0550` |  |
| `Vehicle:GetPos` | `Lua_ObjectProxy_GetPos` | `000A0590` |  |
| `Vehicle:GetRadius` | `Lua_ObjectProxy_GetRadius` | `000A05D0` |  |
| `Vehicle:HideOnRadar` | `Lua_ObjectProxy_HideOnRadar` | `000A05F0` |  |
| `Vehicle:SetFlashing` | `Lua_ObjectProxy_SetFlashing` | `000A0610` |  |
| `Vehicle:SetRadarColour` | `Lua_ObjectProxy_SetRadarColour` | `000A0650` |  |
| `Vehicle:ShowOnRadar` | `Lua_ObjectProxy_ShowOnRadar` | `000A0600` |  |
| `Vehicle:Break` | `Lua_Vehicle_Break` | `000A4D60` |  |
| `Vehicle:Destroyed` | `Lua_Vehicle_Destroyed` | `000A06D0` |  |
| `Vehicle:DestroyVehicle` | `Lua_Vehicle_DestroyVehicle` | `000A2DD0` |  |
| `Vehicle:GetArmourLevel` | `Lua_Vehicle_GetArmourLevel` | `000A0710` |  |
| `Vehicle:GetHealth` | `Lua_Vehicle_GetHealth` | `000A0740` |  |
| `Vehicle:FireWeapon` | `Lua_Vehicle_FireWeapon` | `000A2E40` |  |
| `Vehicle:GetFrontHealth` | `Lua_Vehicle_GetFrontHealth` | `000A0760` |  |
| `Vehicle:GetLeftHealth` | `Lua_Vehicle_GetLeftHealth` | `000A0780` |  |
| `Vehicle:GetBackHealth` | `Lua_Vehicle_GetBackHealth` | `000A07A0` |  |
| `Vehicle:GetRightHealth` | `Lua_Vehicle_GetRightHealth` | `000A07C0` |  |
| `Vehicle:GetSpeed` | `Lua_Vehicle_GetSpeed` | `000A2E90` |  |
| `Vehicle:HideDebugPanel` | `Lua_Vehicle_HideDebugPanel` | `000A6460` |  |
| `Vehicle:MoveTo` | `Lua_Vehicle_MoveTo` | `000A4D70` |  |
| `Vehicle:SetArmourLevel` | `Lua_Vehicle_SetArmourLevel` | `000A07E0` |  |
| `Vehicle:SetFrontHealth` | `Lua_Vehicle_SetFrontHealth` | `000A08B0` |  |
| `Vehicle:SetHealth` | `Lua_Vehicle_SetHealth` | `000A0860` |  |
| `Vehicle:SetLeftHealth` | `Lua_Vehicle_SetLeftHealth` | `000A0900` |  |
| `Vehicle:SetBackHealth` | `Lua_Vehicle_SetBackHealth` | `000A0950` |  |
| `Vehicle:SetRightHealth` | `Lua_Vehicle_SetRightHealth` | `000A09A0` |  |
| `Vehicle:ShowDebugPanel` | `Lua_Vehicle_ShowDebugPanel` | `000A64A0` |  |
| `Vehicle:TurnTo` | `Lua_Vehicle_TurnTo` | `000A4F00` |  |

## Agent  (41 methods)

| Function | Handler | Address | Used |
|---|---|---|---|
| `Agent:FlashFor` | `Lua_ObjectProxy_FlashFor` | `000A0550` |  |
| `Agent:GetPos` | `Lua_ObjectProxy_GetPos` | `000A0590` |  |
| `Agent:GetRadius` | `Lua_ObjectProxy_GetRadius` | `000A05D0` |  |
| `Agent:HideOnRadar` | `Lua_ObjectProxy_HideOnRadar` | `000A05F0` |  |
| `Agent:SetFlashing` | `Lua_ObjectProxy_SetFlashing` | `000A0610` |  |
| `Agent:SetRadarColour` | `Lua_ObjectProxy_SetRadarColour` | `000A0650` |  |
| `Agent:ShowOnRadar` | `Lua_ObjectProxy_ShowOnRadar` | `000A0600` |  |
| `Agent:AddWeapon` | `Lua_Agent_AddWeapon` | `000B5840` |  |
| `Agent:AnimateUnderScriptControl` | `Lua_Agent_AnimateUnderScriptControl` | `000AE600` |  |
| `Agent:AnimateNormally` | `Lua_Agent_AnimateNormally` | `000AE630` |  |
| `Agent:AnimFinished` | `Lua_Agent_AnimFinished` | `000B0060` | ✔ |
| `Agent:AttachToVehicle` | `Lua_Agent_AttachToVehicle` | `000B01C0` |  |
| `Agent:Break` | `Lua_Agent_Break` | `000B0280` |  |
| `Agent:ClearAllBehaviours` | `Lua_Agent_ClearAllBehaviours` | `000AE720` |  |
| `Agent:ClearBehaviour` | `Lua_Agent_ClearBehaviour` | `000AE770` |  |
| `Agent:DriveVehicle` | `Lua_Agent_DriveVehicle` | `000AE7C0` |  |
| `Agent:EquipWeapon` | `Lua_Agent_EquipWeapon` | `000B6180` |  |
| `Agent:FreezeControls` | `Lua_Agent_FreezeControls` | `000AE830` | ✔ |
| `Agent:GetHealth` | `Lua_Agent_GetHealth` | `000AE9C0` |  |
| `Agent:GetHeadOri` | `Lua_Agent_GetHeadOri` | `000AE860` |  |
| `Agent:GetHeadPos` | `Lua_Agent_GetHeadPos` | `000AE940` |  |
| `Agent:GetSpeed` | `Lua_Agent_GetSpeed` | `000AEA00` |  |
| `Agent:GetVehicle` | `Lua_Agent_GetVehicle` | `000AEA50` |  |
| `Agent:HideDebugPanel` | `Lua_Agent_HideDebugPanel` | `000B02F0` |  |
| `Agent:IsDead` | `Lua_Agent_IsDead` | `000AEAC0` |  |
| `Agent:IsDriving` | `Lua_Agent_IsDriving` | `000AEB20` | ✔ |
| `Agent:Message` | `Lua_Agent_Message` | `000B2E10` |  |
| `Agent:MoveTo` | `Lua_Agent_MoveTo` | `000B0620` |  |
| `Agent:PlayAnim` | `Lua_Agent_PlayAnim` | `000B0750` |  |
| `Agent:Recreate` | `Lua_Agent_Recreate` | `000B0960` |  |
| `Agent:RestoreControls` | `Lua_Agent_RestoreControls` | `000AEBE0` | ✔ |
| `Agent:Ride` | `Lua_Agent_Ride` | `000AEC50` | ✔ |
| `Agent:SetBehaviour` | `Lua_Agent_SetBehaviour` | `000B3100` |  |
| `Agent:SetHealth` | `Lua_Agent_SetHealth` | `000AEB70` |  |
| `Agent:SetStartNode` | `Lua_Agent_SetStartNode` | `000B0840` |  |
| `Agent:ShowDebugPanel` | `Lua_Agent_ShowDebugPanel` | `000B08C0` |  |
| `Agent:StopVehicle` | `Lua_Agent_StopVehicle` | `000AEBB0` |  |
| `Agent:StoreStartPos` | `Lua_Agent_StoreStartPos` | `000B0900` |  |
| `Agent:SwapCharacter` | `Lua_Agent_SwapCharacter` | `000B33D0` | ✔ |
| `Agent:TurnTo` | `Lua_Agent_TurnTo` | `000B32C0` |  |
| `Agent:UseTrack` | `Lua_Agent_UseTrack` | `000AECE0` |  |

## Trigger  (11 methods)

| Function | Handler | Address | Used |
|---|---|---|---|
| `Trigger:FlashFor` | `Lua_ObjectProxy_FlashFor` | `000A0550` |  |
| `Trigger:GetPos` | `Lua_ObjectProxy_GetPos` | `000A0590` |  |
| `Trigger:GetRadius` | `Lua_ObjectProxy_GetRadius` | `000A05D0` |  |
| `Trigger:HideOnRadar` | `Lua_ObjectProxy_HideOnRadar` | `000A05F0` |  |
| `Trigger:SetFlashing` | `Lua_ObjectProxy_SetFlashing` | `000A0610` |  |
| `Trigger:SetRadarColour` | `Lua_ObjectProxy_SetRadarColour` | `000A0650` |  |
| `Trigger:ShowOnRadar` | `Lua_ObjectProxy_ShowOnRadar` | `000A0600` |  |
| `Trigger:Disable` | `Lua_Trigger_Disable` | `000B0A00` |  |
| `Trigger:Enable` | `Lua_Trigger_Enable` | `000B0A20` |  |
| `Trigger:IsDisabled` | `Lua_Trigger_IsDisabled` | `000AED80` |  |
| `Trigger:IsEnabled` | `Lua_Trigger_IsEnabled` | `000AEDE0` |  |

## Standard libraries

- **base** (25): `error`, `getmetatable`, `setmetatable`, `getfenv`, `setfenv`, `next`, `ipairs`, `pairs`, `print`, `tonumber`, `tostring`, `type`, `assert`, `unpack`, `rawequal`, `rawget`, `rawset`, `pcall`, `xpcall`, `collectgarbage`, `gcinfo`, `loadfile`, `dofile`, `loadstring`, `require`
- **coroutine** (5): `create`, `wrap`, `resume`, `yield`, `status`
- **debug** (9): `getlocal`, `getinfo`, `gethook`, `getupvalue`, `sethook`, `setlocal`, `setupvalue`, `debug`, `traceback`
- **math** (24): `abs`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `atan2`, `ceil`, `floor`, `mod`, `frexp`, `ldexp`, `sqrt`, `min`, `max`, `log`, `log10`, `exp`, `deg`, `pow`, `rad`, `random`, `randomseed`
- **string** (12): `len`, `sub`, `lower`, `upper`, `char`, `rep`, `byte`, `format`, `dump`, `find`, `gfind`, `gsub`
- **table** (8): `concat`, `foreach`, `foreachi`, `getn`, `setn`, `sort`, `insert`, `remove`
