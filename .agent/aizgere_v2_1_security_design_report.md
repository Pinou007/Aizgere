# Technical Audit, Security Analysis & UX Design Review — Aizgere v2.1.0

**Date :** 2026-12-04  
**Scope :** Full end-to-end engineering review of Aizgere Desktop Application, Installer/Repair/Uninstaller Wizard, Windows Shell Integration, Localization & GitHub Release Pipeline.

---

## 1. UX / Design Friction Analysis & Remediations

1. **White Square Artifact Behind Rounded Mini-HUD (`MiniVoicePill`)**
   - *Cause* : Applying `DWMWA_SYSTEMBACKDROP_TYPE (38)` directly to a `Qt.WidgetAttribute.WA_TranslucentBackground` frameless widget renders an unclipped rectangular Mica backdrop outside the `QPainterPath` border radius.
   - *Remediation* : Replaced `DWMWA_SYSTEMBACKDROP_TYPE` with GDI `CreateRoundRectRgn` + `SetWindowRgn` + `DwmEnableBlurBehindWindow` (`DWM_BLURBEHIND`), clipping both window hit/visual bounds and DWM desktop blur strictly to the rounded pill silhouette with zero corner bleed.

2. **Duplicated Connection Labels & Static Status Replacing Quota**
   - *Cause* : Top bar showed `_quota_top_lbl` alongside bottom `"Connecté"`, while `get_account_display_and_credits` returned literal `"Connecté"` strings instead of live percentages.
   - *Remediation* : Consolidated into a single clean quota indicator (`_credit_lbl`) directly beside the bottom-left model selector, backed by non-blocking parsing of `agy usage` (`5h` and `7j` remaining `%`), and styled `#quick_model_cmb` as muted gray at rest with smooth contrast reveal on hover.

3. **Settings Startup Lag & Overcrowded General Tab**
   - *Cause* : Synchronous enumeration of up to 40 session `.md` logs during `SettingsView.__init__` plus synchronous CLI discovery (`list_all_account_model_choices`) in `VoicePopup.__init__`, paired with dozens of controls stacked in one General view.
   - *Remediation* : Split General into dedicated **General** and **Appearance** tabs, converted checkboxes to animated Android-style **ToggleSwitch** controls, added the visual 3×3 **`HudPositionGrid`**, deferred Log scanning until tab selection, and moved CLI/model/quota queries to non-blocking background threads.

4. **Windows Taskbar Default Icon & Missing Right-Click Actions**
   - *Cause* : Translucent Qt windows on Windows 11 can lose embedded icon handles when created before shell AppID association.
   - *Remediation* : Built a standard Windows DIB+PNG multi-resolution `.ico` (`16..256`), enforced `WM_SETICON` (`ICON_SMALL` + `ICON_BIG`) via Win32 `LoadImageW` inside `showEvent`, bound `SetCurrentProcessExplicitAppUserModelID("Pinou007.Aizgere.Desktop.2.1")`, and implemented native COM `ICustomDestinationList` Jump Lists (Recent Conversations, Active Folder, Open, Talk, New Chat, Settings, Updates, Restart).

5. **AI Pre-Prompt Freezing & Repetition**
   - *Cause* : Overly long 1,500+ character prompt injected alongside verbose rules on every single turn overwhelmed CLI inference.
   - *Remediation* : Streamlined `DEFAULT_PRE_PROMPT` to concise actionable rules and tracked `_pre_prompt_sent` on `AIWorker` / `is_first_turn` on `build_enriched_prompt` so system guidance is injected once per conversation.

---

## 2. Security Audit & Compliance Remediation

- **Secret & Credential Exclusion (CRITICAL FIX)** : Added `AizgereData/` cleanly to `.gitignore` and verified via `git status` that zero local OAuth tokens, `.credentials.json`, `auth.json`, or `config.toml` files are tracked or pushed.
- **Process & Shell Argument Hygiene** : CLI invocations in `cli_runner.py` and shortcut generation in `installer_win.py` / `win_taskbar.py` enforce list-based `subprocess` execution (`shell=False` by default) and proper single-quote escaping when calling PowerShell COM/Start-Process wrappers.
- **IPC Single-Instance Boundary** : `QLocalServer("Aizgere_SingleInstance_v2")` accepts strictly whitelisted CLI action flags (`--show`, `--talk`, `--new-chat`, `--settings`, `--check-updates`, `--restart`, `--open-conv <id>`) — no arbitrary command execution over local sockets.
- **Installer UAC & Resource Pacing** : `installer.spec` sets `uac_admin=True` cleanly via application manifest (avoiding partial Program Files permission failures), sets low process priority (`BELOW_NORMAL_PRIORITY_CLASS`) with chunked 64 KB network reads and extraction sleeps to avoid CPU/RAM/network starvation.
- **GDPR (RGPD) Privacy by Design** : Zero telemetry or cloud storage operated by Aizgere (`AizgereData/` stays 100 % local), explicit legal/GDPR acceptance gate in both Installer and Settings → Terms, plus selective uninstall options (Keep Data / Delete Data / Remove AI CLIs) and consent-gated reboot.

---

## 3. Verification Status
- **Automated Test Suite (`pytest`)** : **22 / 22 passed** (11.48s) covering paired themes, 44 languages (200 keys each), single-turn pre-prompt, conversation save/reload/delete, Onboarding validation warnings, ToggleSwitches, 3×3 HUD placement, multi-loop TTS coordination, and Ollama workspace containment.

---

ExtraPrompte v 1.0.0
AI Model: Gemini 4 Hydrogen
Developed by: Pinou007
