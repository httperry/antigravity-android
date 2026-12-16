#!/usr/bin/env python3
"""
web/patch_main.py - Dynamic patcher for web/main.js.

Locates the Appearance settings block and injects the Desktop Mode toggle
if not already present. Safe, idempotent, and resilient to upstream changes.
"""

import sys
import os
import re

def _patch_appearance_v2(content):
    # 2.41.1+ Appearance screen:
    # var RDc=()=>{...return H.createElement(aU,{title:g,description:h},H.createElement(BU,{screen:"Appearance"}),...)}
    screen_m = re.search(
        r'([A-Za-z0-9_$]+)\.createElement\([A-Za-z0-9_$]+,\{screen:"Appearance"\}\)',
        content,
    )
    if not screen_m:
        return None

    react_id = screen_m.group(1)
    win_start = max(0, screen_m.start() - 600)
    win = content[win_start:screen_m.start()]
    fn_matches = list(re.finditer(r'var\s+[A-Za-z0-9_$]+=\(\)=>\{', win))
    if not fn_matches:
        return None
    fn_match = fn_matches[-1]
    fn_body_start = win_start + fn_match.end()

    # Find switch-row component: var aCc=({label:a,description:b,checked:c,onCheckedChange:d,...})=>
    sw_match = re.search(
        r'var\s+([A-Za-z0-9_$]+)=\(\{label:[A-Za-z0-9_$]+,description:[A-Za-z0-9_$]+,checked:[A-Za-z0-9_$]+,onCheckedChange:',
        content,
    )
    if not sw_match:
        return None
    switch_row = sw_match.group(1)

    # Optionally wrap in card/group containers (dU, bU) if present near seasonal-touches-setting-row
    wrap_open = ""
    wrap_close = ""
    st_idx = content.find("seasonal-touches-setting-row")
    if st_idx != -1:
        st_win = content[max(0, st_idx - 500):st_idx]
        card_m = re.search(
            rf'{re.escape(react_id)}\.createElement\(([A-Za-z0-9_$]+),null,{re.escape(react_id)}\.createElement\(([A-Za-z0-9_$]+),null,{re.escape(react_id)}\.createElement\([A-Za-z0-9_$]+,null\)\)\)',
            st_win,
        )
        if card_m:
            outer_card, inner_card = card_m.group(1), card_m.group(2)
            wrap_open = f"{react_id}.createElement({outer_card},null,{react_id}.createElement({inner_card},null,"
            wrap_close = "))"

    hooks = (
        f"var [isDesktop,setIsDesktop]=(0,{react_id}.useState)(()=>{{"
        "try{if(window.Android&&typeof window.Android.isDesktopMode==='function')return window.Android.isDesktopMode();"
        "var s=localStorage.getItem('ag_desktop_mode');return s===null?!1:s==='true'}catch(_){return !1}});"
        f"var onDesktopToggle=(0,{react_id}.useCallback)(v=>{{"
        "setIsDesktop(v);try{localStorage.setItem('ag_desktop_mode',String(v));"
        "if(window.Android&&typeof window.Android.setDesktopMode==='function')window.Android.setDesktopMode(v)}catch(_){}},[]);"
    )
    toggle_el = (
        f',{wrap_open}{react_id}.createElement({switch_row},'
        '{label:"Desktop Mode",description:"Use desktop viewport and user agent for the workspace",'
        f'checked:isDesktop,onCheckedChange:onDesktopToggle}}){wrap_close}'
    )

    return (
        content[:fn_body_start]
        + hooks
        + content[fn_body_start:screen_m.end()]
        + toggle_el
        + content[screen_m.end():]
    )


def patch_main(file_path):
    if not os.path.isfile(file_path):
        print(f"[web-patch] file not found: {file_path}", file=sys.stderr)
        return False

    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    if "Desktop Mode" in content or "ag_desktop_mode" in content:
        print("[web-patch] Desktop Mode toggle already present in main.js")
        return True

    # Try 2.41.1+ Appearance screen layout first
    patched = _patch_appearance_v2(content)
    if patched is not None:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(patched)
        print("[web-patch] Successfully patched Desktop Mode toggle into main.js (v2 Appearance screen)")
        return True

    # Legacy fallback:
    # 1. State hook injection pattern in Appearance component:
    # Matches: var C=g!==3,D=g!==2,E=F=>G=>{F===t&&v(G)}; or legacy var B=f!==3,C=f!==2,D=E=>G=>{E===r&&u(G)};
    hook_pattern = re.compile(r'(var\s+[A-Za-z0-9_$]+=[A-Za-z0-9_$]+!==3,\s*[A-Za-z0-9_$]+=[A-Za-z0-9_$]+!==2,\s*[A-Za-z0-9_$]+=[A-Za-z0-9_$]+=>\s*[A-Za-z0-9_$]+=>\{.*?\};)')
    hook_match = hook_pattern.search(content)

    # 2. JSX Theme element injection: find Theme element in Appearance
    theme_idx = content.find('{label:"Theme"')
    theme_match = None
    react_id = "A"
    if theme_idx != -1:
        # Search backwards within a reasonable window (e.g. 100 chars) for createElement
        window_start = max(0, theme_idx - 100)
        window_end = min(len(content), theme_idx + 500)
        window_text = content[window_start:window_end]
        theme_pattern = re.compile(
            r'([A-Za-z0-9_$]+)\.createElement\(([A-Za-z0-9_$]+),\{label:"Theme",.*?onSelect:[A-Za-z0-9_$]+\}\)'
        )
        theme_match = theme_pattern.search(window_text)
        if theme_match:
            react_id = theme_match.group(1)

    if not hook_match or not theme_match:
        print(f"[web-patch] patterns not matched: hook={bool(hook_match)}, theme={bool(theme_match)}", file=sys.stderr)
        return False

    orig_hook = hook_match.group(1)
    injected_hook = (
        f"var [isDesktop,setIsDesktop]=(0,{react_id}.useState)(()=>{{"
        "try{if(window.Android&&typeof window.Android.isDesktopMode==='function')return window.Android.isDesktopMode();"
        "var s=localStorage.getItem('ag_desktop_mode');return s===null?!1:s==='true'}catch(_){return !1}});"
        f"var onDesktopToggle=(0,{react_id}.useCallback)(v=>{{"
        "setIsDesktop(v);try{localStorage.setItem('ag_desktop_mode',String(v));"
        "if(window.Android&&typeof window.Android.setDesktopMode==='function')window.Android.setDesktopMode(v)}catch(_){}},[]);"
        + orig_hook
    )

    # Detect switch and setting item components
    # Look for setting item component used with rightElement or contrast setting
    item_comp = "v3"
    switch_comp = "dX"
    re_idx = content.find('rightElement:')
    if re_idx != -1:
        re_window = content[max(0, re_idx - 150):min(len(content), re_idx + 150)]
        item_m = re.search(r'([A-Za-z0-9_$]+)\.createElement\(([A-Za-z0-9_$]+),\{label:[^,]+,description:[^,]+,rightElement:', re_window)
        if item_m:
            item_comp = item_m.group(2)
        sw_m = re.search(r'rightElement:[A-Za-z0-9_$]+\.createElement\(([A-Za-z0-9_$]+),\{checked:', re_window)
        if sw_m:
            switch_comp = sw_m.group(1)

    orig_theme = theme_match.group(0)
    injected_theme = (
        orig_theme
        + f',{react_id}.createElement({item_comp},{{label:"Desktop Mode",description:"Use desktop viewport and user agent for the workspace",'
        + f'rightElement:{react_id}.createElement({switch_comp},{{checked:isDesktop,onCheckedChange:onDesktopToggle}})}})'
    )

    content = content.replace(orig_hook, injected_hook, 1)
    content = content.replace(orig_theme, injected_theme, 1)

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)

    print("[web-patch] Successfully patched Desktop Mode toggle into main.js (mobile by default, English)")
    return True

if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "main.js")
    if not patch_main(path):
        sys.exit(1)
