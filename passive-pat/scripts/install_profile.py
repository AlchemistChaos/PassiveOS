#!/usr/bin/env python3
"""Install Passive Pat's operator system prompt into a dedicated Hermes profile.

Per `.context/plan/operator-system-prompt.md` §3, Pat's identity ships as the
plugin file ``SOUL.md`` and the operator runs Pat under its OWN Hermes profile so
"You are Passive Pat" is in the *stable, cached tier of the system prompt on every
turn, with zero opt-in* — and never bleeds into the user's general Hermes use.

This installer (stdlib-only; mirrors hermes-health-apollo's
``scripts/install_local.py`` copy-into-profile pattern) sets up that profile:

  1. Copies ``SOUL.md`` -> ``<profile_home>/SOUL.md``       (the identity slot).
  2. Symlinks the plugin into ``<profile_home>/plugins/passive-pat`` so the
     profile's plugin discovery finds it.
  3. Ensures ``<profile_home>/config.yaml`` enables the plugin + keeps the Codex
     provider (clones the root config when present, else writes a minimal one).
  4. Drops a copy of ``kickoff.txt`` in the profile home for the launcher.

Run Pat under the profile:  ``hermes -p passive-pat`` (HERMES_HOME becomes
``<root>/profiles/passive-pat``). The DEFAULT profile is never modified.

    python3 scripts/install_profile.py            # -> ~/.hermes/profiles/passive-pat
    python3 scripts/install_profile.py --profile pat --root /custom/.hermes
    python3 scripts/install_profile.py --destination /abs/profile/home
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parents[1]   # the passive-pat plugin dir
PLUGIN_NAME = "passive-pat"


def _default_root() -> Path:
    """The Hermes root (~/.hermes on POSIX). If HERMES_HOME points at a profile
    (<root>/profiles/<name>), return its <root>; else the platform default."""
    env = os.environ.get("HERMES_HOME", "").strip()
    if env:
        p = Path(env)
        if p.parent.name == "profiles":
            return p.parent.parent
        return p
    return Path.home() / ".hermes"


def _minimal_config() -> str:
    return (
        "model:\n"
        "  default: gpt-5-codex\n"
        "  provider: openai-codex\n"
        "plugins:\n"
        "  enabled:\n"
        f"  - {PLUGIN_NAME}\n"
        "  disabled: []\n"
    )


def install(profile_home: Path, root: Path, link_plugin: bool = True,
            write_config: bool = True) -> dict:
    result: dict = {"ok": False, "profile_home": str(profile_home), "actions": []}

    profile_home.mkdir(parents=True, exist_ok=True)

    # 1) SOUL.md — the identity slot (stable tier, every turn).
    soul_src = PLUGIN_DIR / "SOUL.md"
    if not soul_src.exists():
        result["error"] = f"SOUL.md not found at {soul_src}"
        return result
    soul_dst = profile_home / "SOUL.md"
    shutil.copyfile(soul_src, soul_dst)
    result["actions"].append(f"copied SOUL.md -> {soul_dst}")

    # 2) plugin discoverable in this profile.
    if link_plugin:
        plugins_dir = profile_home / "plugins"
        plugins_dir.mkdir(parents=True, exist_ok=True)
        link = plugins_dir / PLUGIN_NAME
        try:
            if link.is_symlink() or link.exists():
                if link.is_symlink() and link.resolve() == PLUGIN_DIR.resolve():
                    result["actions"].append(f"plugin symlink already correct: {link}")
                else:
                    result["actions"].append(f"plugin path already exists (left as-is): {link}")
            else:
                link.symlink_to(PLUGIN_DIR, target_is_directory=True)
                result["actions"].append(f"symlinked plugin -> {link}")
        except OSError as exc:
            result["actions"].append(f"could not symlink plugin ({exc}); copy it manually")

    # 3) config.yaml — enable plugin + keep the Codex provider. Never overwrite
    #    an existing profile config; clone the root config when available.
    if write_config:
        cfg_dst = profile_home / "config.yaml"
        if cfg_dst.exists():
            result["actions"].append(f"config.yaml already present (left as-is): {cfg_dst}")
        else:
            root_cfg = root / "config.yaml"
            if root_cfg.exists():
                shutil.copyfile(root_cfg, cfg_dst)
                result["actions"].append(
                    f"cloned root config -> {cfg_dst} (verify it lists '{PLUGIN_NAME}' under plugins.enabled)"
                )
            else:
                cfg_dst.write_text(_minimal_config(), encoding="utf-8")
                result["actions"].append(f"wrote minimal config.yaml -> {cfg_dst}")

    # 4) kickoff.txt — the launcher's first user-turn message.
    kick_src = PLUGIN_DIR / "kickoff.txt"
    if kick_src.exists():
        kick_dst = profile_home / "passive-pat-kickoff.txt"
        shutil.copyfile(kick_src, kick_dst)
        result["actions"].append(f"copied kickoff.txt -> {kick_dst}")

    result["ok"] = True
    result["run_with"] = f"HERMES_HOME={profile_home} hermes ...   (or: hermes -p {profile_home.name})"
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", default=PLUGIN_NAME, help="Profile name (default: passive-pat).")
    ap.add_argument("--root", default=None, help="Hermes root (default: ~/.hermes or HERMES_HOME root).")
    ap.add_argument("--destination", default=None, help="Override the full profile-home path.")
    ap.add_argument("--no-link-plugin", action="store_true", help="Do not symlink the plugin into the profile.")
    ap.add_argument("--no-config", action="store_true", help="Do not create the profile config.yaml.")
    args = ap.parse_args()

    root = Path(args.root) if args.root else _default_root()
    profile_home = Path(args.destination) if args.destination else (root / "profiles" / args.profile)

    res = install(profile_home, root,
                  link_plugin=not args.no_link_plugin,
                  write_config=not args.no_config)
    print(json.dumps(res, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
