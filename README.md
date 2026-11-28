# Fichero label printer for Home Assistant

A Home Assistant app (add-on) that prints text, auto-fitted and centred, on a
Fichero (AiYin D11s) Bluetooth label printer. See `fichero_label/DOCS.md`.

## Install

Settings → Add-ons (Apps) → Add-on store → ⋮ → Repositories → add
`https://github.com/remielowik/ha-fichero-label`, then install
**Fichero Label Printer**, start it and enable **Show in sidebar**.

## Install (local add-on, alternative)

1. Copy the `fichero_label` folder to the `/addons` share of Home Assistant
   (Samba share `addons`, or `/addons` in the SSH / Terminal add-on).
2. Settings → Add-ons (Apps) → Add-on store → ⋮ → **Check for updates**.
3. Open **Fichero Label Printer** under *Local add-ons*, install, start, and
   enable **Show in sidebar**.
