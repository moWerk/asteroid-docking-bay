# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: 2026 Timo Könnecke (moWerk) <mo@mowerk.net>
# SPDX-FileCopyrightText: 2023 Ed Beroset <beroset@ieee.org>
"""The single-page web UI (HTML/CSS/JS), served verbatim by webapp."""

from __future__ import annotations

_WEB_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="dark">
  <title>asteroid-docking-bay</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Archivo+Narrow:wght@400;700&display=swap" rel="stylesheet">
  <style>
    *{box-sizing:border-box;margin:0;padding:0}
    /* Side margin scales with the viewport: ~0 up to a 960px (half-FHD/tablet)
       width so the table uses the whole screen, then grows on larger displays
       so an FHD view is not stretched edge to edge. */
    body{background:#0d1117;color:#c9d1d9;font:13px/1.6 'Cascadia Code','Fira Mono',monospace;padding:14px max(0px,calc((100vw - 960px) * 0.17)) 24px}
    .topbar,.berr,.alert,.hdr{padding-left:10px;padding-right:10px}
    h1{font:700 22px/1.4 'Archivo Narrow',sans-serif;color:#58a6ff;margin-bottom:4px;letter-spacing:1px}
    .hdim{color:#30363d;font-weight:400;font-size:16px;letter-spacing:3px}
    .htxt{letter-spacing:3px}
    .meta{color:#6e7681;font-size:11px;margin-bottom:20px}
    /* Fixed top bar: left/right pinned so varying string lengths (the
       update stamp) can never reposition their neighbours. */
    /* Seeded starfield backdrop (moWerk's Depth Drift): a fixed full-viewport
       layer behind everything, so the header and the side margins are painted
       with drifting stars. The table sits on its own solid background. */
    @keyframes drift{from{transform:translateX(-5px)}to{transform:translateX(5px)}}
    #stars{position:fixed;inset:0;z-index:-1;overflow:hidden;pointer-events:none}
    #stars span{position:absolute;line-height:1}
    .topbar{display:flex;justify-content:space-between;color:#6e7681;font-size:11px;margin-bottom:2px}
    .berr{color:#f85149;font-size:12px;margin-bottom:6px}
    .berr:empty{display:none}
    .alert{color:#d29922;font-size:12px;margin-bottom:6px;min-height:1.2em}
    .alert a{color:#58a6ff;text-decoration:none}
    .scrn{cursor:pointer;color:#d29922;margin-left:6px;animation:bpulse 1.4s infinite;-webkit-tap-highlight-color:transparent}
    .scrn:hover{color:#f0b429}
    .hdr{text-align:center}
    /* Control Center overlay */
    .cn{cursor:pointer;border-bottom:1px dotted #4d5561}
    .cn:hover{color:#58a6ff;border-bottom-color:#58a6ff}
    /* A disconnected watch's name dims well down, so the connected (full-white)
       ones stand out at a glance. */
    .offname{opacity:.6}
    .cc{position:fixed;z-index:100;display:none;width:560px;min-width:340px;max-width:94vw;min-height:80px;max-height:calc(100vh - 16px);background:#161b22;border:1px solid #30363d;border-radius:8px;box-shadow:0 10px 34px rgba(0,0,0,.6);font-size:12px;overflow:auto;resize:both}
    .cc-cols{display:flex;flex-wrap:wrap}
    .cc-col{flex:1 1 210px;min-width:200px}
    .cc-sec{padding:8px 14px}
    .cc-sech{font-size:10px;color:#8b949e;text-transform:uppercase;letter-spacing:.6px;border-bottom:1px solid #21262d;padding-bottom:3px;margin-bottom:5px}
    .cc-hd{padding:8px 30px 8px 12px;background:#0d1117;border-bottom:1px solid #30363d;font-weight:700;color:#58a6ff;position:relative;cursor:move;user-select:none}
    .cc-hd .dim{font-weight:400}
    .cc-x{position:absolute;right:10px;top:6px;cursor:pointer;color:#6e7681;font-weight:400;font-size:16px;line-height:1}
    .cc-x:hover{color:#fff}
    .cc-tabs{display:flex;background:#0d1117;border-bottom:1px solid #30363d}
    .cc-tab{flex:1;padding:6px 4px;border:0;background:transparent;color:#8b949e;cursor:pointer;font:inherit;font-size:11px;border-bottom:2px solid transparent}
    .cc-tab:hover{color:#c9d1d9;background:#161b22}
    .cc-tab.on{color:#58a6ff;border-bottom-color:#58a6ff}
    .cc-grid{display:grid;grid-template-columns:auto 1fr;gap:0}
    /* Value sits far right of its label, so band alternate ROWS to tie the two
       together (mo). No column gap — cell padding instead — so a band runs
       unbroken from label to value. The FIRST row under each section title is
       the banded one, which sets the title off against it. */
    .cc-grid>*{padding:2px 5px}
    .cc-grid>*:nth-child(4n+1),.cc-grid>*:nth-child(4n+2){background:rgba(0,0,0,.15)}
    .bc-row:nth-child(odd){background:rgba(0,0,0,.15)}
    /* Rows a touch taller to seat the inline live graph beside the value. */
    .cc-grid .cc-v{min-height:15px;display:flex;align-items:center;justify-content:flex-end;gap:7px}
    .spark{flex:0 0 auto;vertical-align:middle}
    .cc-act.mini{width:auto;flex:1;padding:6px}
    .cc-k{color:#6e7681}
    .cc-v{color:#c9d1d9;text-align:right;font-variant-numeric:tabular-nums;word-break:break-all}
    .cc-tgls{display:flex;flex-wrap:wrap;gap:8px;padding:2px 12px 10px}
    .cc-tgl{flex:1;padding:7px 4px;border-radius:6px;border:1px solid #30363d;background:transparent;cursor:pointer;font:inherit;color:#8b949e}
    .cc-tgl.on{border-color:#3fb950;color:#3fb950}
    /* Screen/demo-mode toggle when active: bright warning yellow (not the
       benign green of wifi/bt) — a forced-on screen is a drain, so its ON
       state should read as an alert. Off state is the plain greyed pill. */
    .cc-tgl.scrnon{border-color:#f0b429;color:#f0b429;background:rgba(240,180,41,.15);font-weight:700}
    .cc-tgl:hover{background:#0d1117}
    .set-tgl{flex:0 0 auto;padding:3px 10px;min-width:46px;font-size:11px}
    .spins{display:flex;gap:5px;align-items:flex-end;justify-content:center;padding:4px 0 10px}
    .spin{display:flex;flex-direction:column;align-items:center;gap:2px;user-select:none}
    .spin-b{border:1px solid #30363d;background:transparent;color:#8b949e;cursor:pointer;font-size:8px;line-height:1;padding:2px 7px;border-radius:4px}
    .spin-b:hover{background:#0d1117;color:#c9d1d9}
    .spin-v{font-variant-numeric:tabular-nums;font-size:15px;color:#c9d1d9;padding:1px 3px;min-width:24px;text-align:center}
    .spin-l{font-size:9px;color:#6e7681;text-transform:uppercase;letter-spacing:.4px}
    .spin-sep{width:8px}
    .qp{display:flex;flex-wrap:wrap;gap:8px;padding:6px 2px 10px}
    .qpb{width:38px;height:38px;border-radius:50%;background:#30363d;border:0;cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0;color:#fff;opacity:.4}
    .qpb.on{opacity:1}
    .qpb:hover{background:#3a4149}
    .qpi{width:60%;height:60%;fill:#fff}
    .wx-row{display:flex;align-items:center;gap:11px;padding:2px 12px 7px}
    .wxi{width:34px;height:34px;flex:0 0 auto;fill:#c9d1d9}
    .wx-t{flex:1;min-width:0}
    .wx-temp{font-size:15px;color:#c9d1d9;font-variant-numeric:tabular-nums}
    .wx-city{font-size:11px;color:#8b949e;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .wx-none{padding:2px 12px 6px;color:#8b949e;font-size:12px}
    .wx-onwatch{padding:1px 12px 4px;font-size:12px;color:#c9d1d9}
    .wx-set{display:flex;gap:6px;padding:2px 12px 10px}
    .wx-in{flex:1;min-width:0;background:#0d1117;border:1px solid #30363d;border-radius:6px;color:#c9d1d9;padding:5px 8px;font:inherit;font-size:12px}
    .cc-act{width:100%;padding:8px;border-radius:6px;border:1px solid #388bfd;background:transparent;color:#388bfd;cursor:pointer;font:inherit}
    .cc-act:hover{background:#0d1f3a}
    .cc-act.done{border-color:#3fb950;color:#3fb950}
    /* Row action floating menus */
    .menu{position:fixed;z-index:110;display:none;min-width:172px;max-height:calc(100vh - 24px);overflow-y:auto;background:#161b22;border:1px solid #30363d;border-radius:7px;box-shadow:0 10px 30px rgba(0,0,0,.6);padding:5px}
    /* Menu items are slim text links (not chunky buttons), coloured by action,
       indented under their category header. */
    .menu-item{display:block;text-align:left;padding:2px 10px;border:none;background:none;color:#c9d1d9;cursor:pointer;font:inherit;line-height:1.6;white-space:nowrap}
    .menu-item:hover:not(:disabled){text-decoration:underline;filter:brightness(1.35)}
    .menu-item:disabled{opacity:.38;cursor:default}
    .menu-item.ch{color:#3fb950}
    .menu-item.dr{color:#d29922}
    .menu-item.po{color:#f85149}
    .menu-item.rb{color:#f0883e}
    .menu-item.bl{color:#d2a8ff}
    .menu-item.wbx{color:#a371f7}
    .menu-item.info{color:#58a6ff}
    /* Destructive items: red, and railed as a group so the dangerous region of
       a menu is visible before it is read. An armed item inverts, so the state
       is unmistakable at a glance rather than a colour shift. */
    .menu-item.danger{color:#f85149}
    .menu-item.danger[data-armed="1"]{background:rgba(248,81,73,.16);font-weight:700;border-radius:4px}
    .exgrp.dangerbox{border-left:3px solid #f85149;margin-left:4px;padding-left:6px}
    .exgrp-hd.dangerhd{color:#f85149}
    .menu-sep{height:1px;background:#30363d;margin:4px 2px}
    .menu-hd{padding:3px 10px 5px;font-size:10px;color:#6e7681}
    /* Every floating menu names what it will act on. Four menus anchored to
       24px dots across 28 dense rows is four chances to command the wrong
       watch, and the menu itself said nothing about which one it held. */
    /* The status row, grouped by KIND. Every item here is persistent UI state:
       what you are looking at (view toggles), what you look THROUGH (panels),
       and the one fleet-wide policy. One-shot ACTIONS were removed from this
       row entirely — the onboard sweep now lives with the registry. Colour is
       no longer inline and no longer arbitrary: a link looks like a link. */
    /* Centred under the title. This row became a flex container when it was
       grouped, and a flex container defaults to flex-start — so it silently
       went left-aligned while every other rule kept working. It reads as a
       caption to the header, not as a toolbar. */
    .meta{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:center;gap:6px 22px}
    .mgrp{display:inline-flex;align-items:baseline;gap:14px}
    .meta a{text-decoration:none}
    .vtog{color:#6e7681;border-bottom:1px dotted #4d5561;padding-bottom:1px}
    .vtog:hover{color:#c9d1d9}
    .vtog.on{color:#c9d1d9;border-bottom-style:solid}
    .mopen{color:#58a6ff}
    .mopen:hover{text-decoration:underline}
    .mpol{gap:7px}
    .mpref.usermode{border-color:#a78bfa;color:#a78bfa}
    .mpref{color:#c9d1d9;border:1px solid #30363d;border-radius:var(--pill-r);padding:1px 9px;font-size:11px}
    .mpref:hover{border-color:#58a6ff;color:#58a6ff}
    .reg-foot{border-top:1px solid #30363d;padding:12px 14px;background:#0d1117;border-radius:0 0 8px 8px}
    .sweep{font-size:12px;line-height:1.5}
    .sweep .dim{display:block;margin-top:4px;max-width:60ch}
    .sweep-acts{display:flex;gap:8px;margin-top:9px}
    .sweep-arm{border-color:#d29922!important;color:#d29922!important}
    .sweep.armed{border-left:3px solid #f85149;padding-left:10px}
    .sweep.armed b{color:#f85149}
    .menu-hd.heldnote{color:#e3b341;white-space:normal;max-width:230px;line-height:1.45}
    .menuid{padding:6px 10px 7px;margin:-5px -5px 5px;background:#0d1117;
      border-bottom:1px solid #30363d;border-radius:7px 7px 0 0;font-size:11px;color:#8b949e}
    .menuid b{color:#c9d1d9;font-weight:400}
    /* Wear is the one item that stays a button — pink, the off-rig action. */
    .menu-wear{display:inline-flex;align-items:center;height:var(--pill-h);margin:3px 10px;padding:0 12px;border-radius:var(--pill-r);border:1px solid #e08a9e;background:none;color:#e0a5b5;cursor:pointer;font:inherit}
    .menu-wear:hover{background:#2a1a1f}
    .menu-wear.on{background:#e08a9e;color:#1a1416}
    /* Execute menu: former buttons become group headers, items indented under. */
    .exgrp-hd{padding:7px 10px 3px;font-size:10px;font-weight:700;color:#8b949e;
      text-transform:uppercase;letter-spacing:.6px;border-top:1px solid #21262d;margin-top:3px}
    .exgrp-hd:first-child{border-top:none;margin-top:0}
    .exgrp{padding-left:9px}
    /* Prominent, non-clickable IP banner at the top of the workbench menu —
       the address you actually need to reach the watch over SSH/WiFi. */
    /* A STACK, not one slot. The old #toast was a single element whose
       textContent each new message overwrote, so a two-step action ("reading
       bootloader…" then the result) destroyed its own first message, and an
       error arriving beside anything else was simply lost. beroset had to
       re-trigger a failing dump to read why it failed. */
    #toasts{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:200;
      display:flex;flex-direction:column;align-items:center;gap:6px;width:max-content;max-width:min(680px,92vw)}
    .tmsg{background:#161b22;border:1px solid #30363d;color:#c9d1d9;padding:9px 16px;border-radius:7px;
      font-size:12px;opacity:0;transform:translateY(20px);transition:.2s;display:flex;align-items:center;
      gap:10px;box-shadow:0 4px 18px rgba(0,0,0,.5);text-align:left}
    .tmsg.show{opacity:1;transform:translateY(0)}
    /* An error is the one message that must not vanish on its own, so it is
       the one that carries a dismiss control and the warning colour. */
    .tmsg.err{border-color:#f85149;color:#ffa198}
    .tmsg-x{background:none;border:none;color:inherit;opacity:.65;cursor:pointer;font:inherit;
      font-size:15px;line-height:1;padding:0 2px;flex:none}
    .tmsg-x:hover{opacity:1}
    .tmsg-all{position:fixed;left:50%;bottom:4px;transform:translateX(-50%);z-index:201;
      background:none;border:none;color:#8b949e;font:inherit;font-size:11px;cursor:pointer;
      text-decoration:underline dotted}
    .tmsg-all:hover{color:#c9d1d9}
    /* Sit BELOW the header and the first watch row rather than at the top of
       the viewport. The mask dims them but leaves them readable, so a first
       time user can see the page they are setting up -- the title, and one
       real row behaving -- instead of a panel floating on a blank screen.
       Clamped so it still fits on a short window, and the panel stays
       draggable if it lands somewhere awkward. */
    /* Fallback only: on open the panel is anchored just below the Orbit
       header by gAnchorBelowOrbit, which measures the table instead of
       guessing at it. This keeps it sane if that measurement finds nothing. */
    #guide{top:clamp(150px,25vh,255px);max-height:calc(94vh - 150px)}
    .gwrap{padding:18px 22px 22px;text-align:center}
    .gtitle{font-weight:700;font-size:19px;margin-bottom:9px}
    .gacts{margin-top:16px;display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:center}
    .ncmtag{color:#fff;font-weight:600;margin-left:4px;letter-spacing:.2px}
    .gskip{color:#6e7681;font-size:12px;margin-left:6px;text-decoration:underline dotted}
    .gskip:hover{color:#8b949e}
    .ginput{background:#0d1117;border:1px solid #30363d;border-radius:6px;color:#c9d1d9;
            padding:6px 9px;font-size:13px;min-width:220px}
    .ginstr{color:#c9d1d9;margin:5px auto 7px;white-space:pre-wrap;line-height:1.55;max-width:52em}
    .gread{font-size:12px;color:#8b949e;border-left:2px solid #30363d;padding:3px 0 3px 9px;margin:10px auto;white-space:pre-wrap;display:inline-block;text-align:left;max-width:52em}
    .gread.pass{border-left-color:#3fb950;color:#c9d1d9}
    .gread.hold{border-left-color:#d29922}
    .gread.stop{border-left-color:#f85149;color:#ffa198}
        .msg-row{display:flex;gap:10px;padding:5px 2px;border-bottom:1px solid #21262d;font-size:12px}
    .msg-row:last-child{border-bottom:none}
    .msg-when{color:#6e7681;white-space:nowrap;font-variant-numeric:tabular-nums}
    .msg-row.err .msg-what{color:#ffa198}
    /* Watch product-photo thumbnail + click-to-enlarge overlay */
    td.thumb{width:34px;padding:2px 2px 2px 0}
    .thumbwrap{position:relative;display:inline-block;line-height:0;vertical-align:middle}
    .thumbfill{position:absolute;z-index:0;background:#000}
    .wthumb{width:30px;height:30px;object-fit:contain;cursor:pointer;vertical-align:middle;border-radius:4px;transition:transform .1s;position:relative;z-index:1}
    .wthumb:hover{transform:scale(1.12)}
    .svgi{width:15px;height:15px;fill:currentColor;vertical-align:-2px}
    /* >=2 icons wide so the base pair never wraps to two rows. Deliberately NOT
       white-space:nowrap — the strip is an inline-flex that never wraps anyway,
       but this same cell carries the Machine Room's "arch · speed · load" text,
       and pinning that to one line pushed the whole table past the viewport. */
    td.stats{min-width:52px}
    td.stats .strip{margin-left:0}
    .strip{margin-left:8px;display:inline-flex;gap:6px;align-items:center;vertical-align:middle}
    /* Every stat is a dot — a glyph in a circle — for one visual language with
       the power dot and the charging circle. The last-seen age, being text, is
       a matching pill rather than a dot. */
    .sdot{display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;
      width:var(--pill-h);height:var(--pill-h);border-radius:50%;border:1px solid;font-size:var(--pill-fs);
      line-height:1;vertical-align:middle;flex:none}
    .sdot .svgi{width:14px;height:14px;vertical-align:0}
    .sdot .pwri{width:15px;height:15px}
    .sdot.on{border-color:#3fb950;color:#3fb950}
    .sdot.err{border-color:#f85149;color:#f85149}
    .sdot.warn{border-color:#d29922;color:#d29922}
    .sdot.dim{border-color:#3d4756;color:#8b949e}
    .sdot.chg{border-color:#238636;background:#238636;color:#f2cc60}   /* charging: yellow bolt on green */
    .sdot.drain{border-color:#3d4756;color:#8b949e;animation:drainpulse 1.4s ease-in-out infinite}
    .sdot.flaps{font-size:10px;font-weight:700;font-variant-numeric:tabular-nums}
    .cbadge.ssh.noaddr{border-color:#f85149;color:#f85149}
    .sdot.wanze{border-color:#8957e5;color:#d2a8ff}
    .cbadge.wanze{border-color:#8957e5;color:#d2a8ff;animation:drainpulse 1.4s ease-in-out infinite}
    .cbadge.held{border-color:#e3b341;color:#e3b341;margin-left:6px}
    .sdot[onclick]{cursor:pointer}
    .sdot.spark:hover,.sdot[onclick]:hover{background:rgba(88,166,255,.12)}
    @keyframes drainpulse{0%,100%{opacity:.3}50%{opacity:.85}}
    /* Last-seen age is not a pill — it trails the Stats dots as plain text. */
    .lastseen{color:#6e7681;font-size:11px;white-space:nowrap}
    .spark-svg{display:block;padding:2px 8px 8px;background:#0d1117}
    .wimg{position:fixed;z-index:120;display:none;
          background:#161b22;border:1px solid #30363d;border-radius:10px;
          box-shadow:0 12px 40px rgba(0,0,0,.6);padding:14px;max-width:94vw;max-height:92vh;overflow:auto}
    .wimg-hd{display:flex;justify-content:space-between;align-items:baseline;gap:20px;margin-bottom:10px;
             color:#58a6ff;font-weight:700;cursor:move;user-select:none}
    .wimg-hd .dim{font-weight:400;font-size:11px}
    .wimg-x{cursor:pointer;color:#6e7681;font-size:18px;line-height:1}
    .wimg-x:hover{color:#fff}
    /* Product photo (left) and live screenshot (right) side by side at one
       shared height, so both read as the same size whatever the screen aspect. */
    .wimg-body{display:flex;gap:18px;align-items:flex-start;flex-wrap:nowrap;justify-content:center}
    .device{display:inline-block}
    .dev-frame{position:relative;display:inline-block;line-height:0}
    .dev-prod{display:block;height:230px;width:auto;max-width:44vw;position:relative;z-index:2}
    .device.cut .dev-prod{max-width:none;height:auto}   /* JS (sizeComposite) sets the width, aspect-safe */
    .dev-shot{position:absolute;z-index:1;object-fit:contain}   /* preserve aspect (no squish) and never over-scale past the cutout */
    .dev-fill{position:absolute;z-index:0;background:#000}
    .dev-hands{position:absolute;z-index:1;pointer-events:none}   /* over the shot, under the bezel */
    /* Grab dots for the free/calibrate hand drag. They ride a ring outside the
       watch so neither hand can occlude the other's hit area, and they are
       told apart by size and colour the way the hands themselves are: the hour
       marker is the shorter, heavier one. */
    /* pointer-events:auto is load-bearing: the ring is pointer-events:none so
       it cannot eat clicks meant for the watch, and a child of that stays
       inert unless it opts back IN. Without it the dots looked right and did
       nothing — the press fell through to the product image underneath and
       started a native image drag instead. */
    .hgrab{position:absolute;transform:translate(-50%,-50%);border-radius:50%;
      border:1px solid;background:#0d1117;color:inherit;cursor:grab;pointer-events:auto;
      font:600 10px/1 inherit;display:flex;align-items:center;justify-content:center;
      padding:0;touch-action:none;user-select:none;box-shadow:0 2px 8px rgba(0,0,0,.6)}
    .hgrab:active{cursor:grabbing}
    .horbit{position:absolute;border:1px solid #30363d;border-radius:50%;pointer-events:none}
    .hgrab-hr{width:22px;height:22px;border-color:#d6c7ff;color:#d6c7ff}
    .hgrab-min{width:17px;height:17px;border-color:#8b949e;color:#c9d1d9}
    .hgrab:hover{background:#161b22}
    .hmodes{gap:4px;align-items:center}
    .hmode{background:#0d1420;border:1px solid #30363d;color:#8b949e;border-radius:6px;padding:2px 9px;font-size:12px;cursor:pointer;font-family:inherit}
    .hmode.on{border-color:#a78bfa;color:#d6c7ff;background:rgba(167,139,250,.12)}
    .hchoreo,.hcal{display:inline-flex;gap:4px;align-items:center;flex-wrap:wrap;margin-left:6px}
    .av-sl{display:flex;align-items:center;gap:8px}
    .av-range{flex:1;accent-color:#58a6ff;min-width:90px}
    .av-val{min-width:38px;text-align:right;font-variant-numeric:tabular-nums;color:#c9d1d9;font-size:12px}
    .wimg-ctl{display:flex;flex-direction:column;gap:6px;align-items:center;padding:2px 6px 8px}
    .wimg-ctl-r{display:flex;gap:10px;align-items:flex-end;justify-content:center;flex-wrap:wrap}
    .wimg-shot{height:230px;width:auto;max-width:44vw;object-fit:contain;background:#000}
    .wimg-acts{display:flex;gap:8px;justify-content:center;padding:8px 10px 2px}
    .wimg-cap{color:#6e7681;font-size:10px;text-transform:uppercase;letter-spacing:.5px;text-align:center;margin-top:5px}
    /* Fluid: columns follow the page width with a minimal content margin, so
       the table always fits the viewport (no forced horizontal scroll). Column
       positions may shift slightly with string length — that's fine. */
    /* Milk glass: the table frosts the starfield behind it and rows are only
       semi-opaque, so the stars faintly shine through. Hub headers are a touch
       more transparent than the watch rows; the hover stays light enough not to
       hide the stars. */
    .tblwrap{overflow-x:auto;backdrop-filter:blur(2px);-webkit-backdrop-filter:blur(2px)}
    table{width:100%;border-collapse:collapse}
    th{color:#6e7681;text-align:left;padding:5px 12px;border-bottom:1px solid #21262d;font-size:11px;text-transform:uppercase;letter-spacing:1px;font-weight:normal}
    td{padding:7px 8px;border-bottom:1px solid #161b22;vertical-align:middle}
    .wr td{background:rgba(13,17,23,.72)}
    /* Port folds into the Power cell: the informative s#/p# label, then the
       toggle — kept on one line. */
    .pcell{white-space:nowrap}
    .pcell .tgl{margin-right:8px}
    /* Smart pills vary in width (ppps / NO! / cycle), so centre them in a
       slightly tighter column. */
    /* Centered columns (Smart/Connection/Battery/Actions); Port/Stats/Watch
       stay left-aligned. */
    .smtc,.batc,.connc,.actc{text-align:center}
    td.smtc{padding-left:6px;padding-right:6px}
    .wr:hover td{background:rgba(32,41,54,.6)}
    .hub-hdr td{background:rgba(13,20,32,.5);color:#6e7681;padding:9px 12px 4px;border-top:1px solid #21262d;border-bottom:1px solid #21262d;font-size:11px;letter-spacing:1px}
    .hub-hdr:first-child td{border-top:none;padding-top:0}
    .hl{color:#58a6ff;font-weight:bold;margin-right:8px}
    .orbit-hdr .hl{color:#a78bfa}
    .orbit-add{float:right;font-weight:400;letter-spacing:0}
    .orbit-add input{width:250px;background:#0d1420;border:1px solid #30363d;color:#c9d1d9;border-radius:5px;padding:2px 7px;font-size:12px;margin-right:5px}
    .orbit-add input:focus{border-color:#a78bfa;outline:none}
    .orbitglyph{opacity:.75;font-size:14px}
    .orbit-ip{font-size:11px;margin-left:6px}
    .orbit-row.offrow{opacity:.72}
    tr.empty td{color:#6e7681}
    tr.empty:hover td{background:#0a0d13}
    .on{color:#3fb950}.off{color:#6e7681}.warn{color:#d29922}.err{color:#f85149}.dim{color:#6e7681}
    .shot-stale{opacity:.55;filter:grayscale(.3)}
    tr.justplugged>td{animation:plug 2s ease-out}
    @keyframes plug{0%{background:rgba(31,111,235,.4)}100%{background:transparent}}
    .wimg-shot.shape-round{border-radius:50%}.wimg-shot.shape-rect{border-radius:4px}
    .ident-right{display:flex}.ident-prod{display:flex;align-items:center;justify-content:center;width:100%}
    .ident-img{max-width:100%;max-height:230px;object-fit:contain}
    .spark-wide{width:100%;height:auto}
    .clps-inner>.cc-sec{border:none;margin:0;padding:0}.clps-inner .cc-sech{display:none}
    .bc-row{display:flex;align-items:center;gap:6px;font-size:10px;line-height:1.5}
    .bc-n{width:128px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#8b949e}
    .bc-track{flex:1;position:relative;height:8px;background:#161b22;border-radius:4px}
    .bc-bar{position:absolute;top:1px;height:6px;background:#3fb950;border-radius:3px}
    .bc-bar.bc-crit{background:#d29922}
    .bc-bar.bc-kern{background:#30506e}
    .bc-run{position:absolute;top:3px;height:2px;background:rgba(63,185,80,.25);border-radius:1px}
    .bc-axis{flex:1;position:relative;height:12px;font-size:9px;color:#6e7681;overflow:hidden}
    .bc-chain{color:#d29922}
    .bc-t{width:44px;text-align:right;color:#8b949e}
    .cc.stale-cc{border-color:#7a5b1e}.cc.stale-cc .cc-hd{background:#241d0e}
    .cc.stale-cc .cc-tgl,.cc.stale-cc .cc-act{opacity:.4;pointer-events:none}   /* offline: controls do nothing, so block + dim them */
    .dot{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:5px;vertical-align:middle}
    .don{background:#3fb950}.doff{background:#30363d}
    /* One set of tokens for every in-row pill, glyph-dot and the port toggle,
       so they all share a height (widths stay content-driven) and a look.
       --pill-h is the port-toggle height — the toggle is the reference size and
       reads it back below. Single-line pills meet this height; a pill whose
       content is too long still wraps to two inner lines and grows. */
    :root{--pill-h:24px;--pill-r:12px;--pill-px:9px;--pill-fs:12px}
    /* Connection-column badges for the abnormal USB modes, so a watch sitting
       in the bootloader or SSH/developer mode stands out from a normal ADB row. */
    /* Pills are inline-block, not flex, so long content (Connection, Battery)
       wraps to a second inner line instead of forcing the column — and the
       table — wider than the viewport. min-height (not height) holds the
       single-line size; a wrapped pill grows past it. */
    .cbadge{display:inline-block;box-sizing:border-box;min-height:var(--pill-h);padding:2px var(--pill-px);border-radius:var(--pill-r);font-size:var(--pill-fs);line-height:1.5;border:1px solid;vertical-align:middle;background:transparent;font-family:inherit}
    /* Manual state correction: carries no colour of its own, so the badge it
       wraps keeps encoding the consequence. The dotted underline is the only
       affordance — enough to invite the click without competing with the
       warning it sits on. */
    .shelvable{border:none;background:none;padding:0;font:inherit;color:inherit;cursor:pointer;
      border-bottom:1px dotted #6e7681;vertical-align:middle}
    .shelvable:hover{border-bottom-color:#c9d1d9;background:rgba(88,166,255,.10)}
    .cbadge.fb{border-color:#f0883e;color:#f0883e}
    .cbadge.adb{border-color:#3fb950;color:#3fb950}
    .cbadge.ssh{border-color:#f0883e;color:#f0883e}
    .cbadge.drain{border-color:#58a6ff;color:#58a6ff}
    .cbadge.wifi{border-color:#39c5cf;color:#39c5cf}
    .cbadge.bat{border-color:#6e7681;color:#c9d1d9}
    .cbadge.orbiting{border-color:#a78bfa;color:#a78bfa}
    /* Machine Room — the compile cluster the dock itself runs on. Teal so it
       reads as a sibling of Orbit (violet) rather than as another hub. */
    .mroom-hdr .hl{color:#5ad1c3}
    .mroom-row.idlerow{opacity:.7}
    .mroom-row.deadrow{opacity:.45}
    .mroom-host{font-size:11px;margin-left:6px}
    /* Temperature. These are LAPTOPS: under sustained compile load they sit
       near their silicon limit by design, and moWerk's own figures put the e15
       fine below ~98C and the w541 spec'd to 100C. So nothing is coloured until
       the limit itself, where throttling starts — a lower threshold would cry
       wolf on two of three nodes permanently. */
    .mtemp{margin-left:6px}
    .mtemp.warm{color:#d29922}
    .mtemp.hot{color:#f85149}
    /* Slot gauge: same visual idiom as the battery bar, so "how full is this
       node" reads the same way as "how full is this watch". */
    .slots{display:inline-block;width:74px;height:9px;border:1px solid #30363d;
           border-radius:5px;overflow:hidden;vertical-align:-1px;background:#0d1117}
    .slots i{display:block;height:100%;background:#3fb950}
    .slots.hot i{background:#d29922}
    /* over-subscribed: the scheduler is pushing MORE jobs than this node
       advertises. Normal under load, but it must not render as merely full. */
    .slots.over{border-color:#d29922}
    .slots.over i{background:repeating-linear-gradient(90deg,#d29922 0 6px,#8a6410 6px 10px)}
    .slots.idle i{background:#30363d}
    .drain-cfg{color:#a78bfa;font-size:10px;letter-spacing:.3px}
    .regmask{position:fixed;inset:0;background:rgba(2,6,14,.6);z-index:40}
    /* Same window affordances as the Control Center: drag by the title bar,
       resize from the corner. A user who has learned one floating window here
       expects the next to behave the same way. overflow:hidden (not visible)
       is what makes `resize` legal at all; the body inside does the scrolling,
       so there is no second scrollbar. */
    .regpanel{position:fixed;top:5vh;left:50%;transform:translateX(-50%);width:min(880px,94vw);max-height:88vh;z-index:41;background:rgba(13,20,32,.97);border:1px solid #30363d;border-radius:10px;box-shadow:0 12px 40px rgba(0,0,0,.5);display:flex;flex-direction:column;
      min-width:340px;min-height:120px;overflow:hidden;resize:both}
    .reg-hd{cursor:move}
    .reg-hd{display:flex;align-items:center;gap:10px;padding:10px 14px;border-bottom:1px solid #21262d}
    .reg-hd b{color:#58a6ff}
    .reg-x{margin-left:auto;color:#8b949e;text-decoration:none;font-size:20px;line-height:1}
    /* min-height:0 is load-bearing, not tidying. This is a flex child in a
       column panel; a flex item's default min-height:auto refuses to shrink
       below its content, so with 30+ watches the body pushed the panel past
       its own max-height instead of scrolling inside it — the window "broke"
       rather than overflowing. */
    .reg-body{overflow:auto;min-height:0}
    /* The Fleet Registry grows with every watch the rig has ever seen. Show
       about ten and scroll the rest; the sticky header keeps the columns
       readable while scrolling. Scoped to #reg so the shorter panels that
       share .reg-body (bt scan, messages, guided setup) are not capped. */
    #reg .reg-body{max-height:min(60vh,26em)}
    .reg-t{width:100%;border-collapse:collapse;font-size:12px}
    .reg-t th{text-align:left;color:#6e7681;font-weight:400;padding:6px 12px;position:sticky;top:0;background:rgba(13,20,32,.99);border-bottom:1px solid #21262d}
    .reg-t td{padding:6px 12px;border-bottom:1px solid #161b22;vertical-align:top}
    .reg-row.has-log{cursor:pointer}
    .reg-row.has-log:hover td{background:rgba(56,139,253,.08)}
    .reg-chev{display:inline-block;width:12px;color:#6e7681}
    .mono{font-family:ui-monospace,monospace;font-size:11px}
    .reg-log{padding:4px 10px 8px 24px}
    .reg-le{padding:5px 0;border-top:1px dashed #21262d;display:grid;grid-template-columns:82px 44px 1fr;gap:8px;align-items:start;font-size:12px}
    .reg-when{color:#a78bfa}
    /* Smart type is blue, not green — green is reserved for the power/charge
       states so it keeps its weight. The known type (ppps) is the brighter
       tone; the untested cycle is a darker shade of the same blue (it is an
       action, so deliberately NOT orange — orange means ambiguous/stale here). */
    .cbadge.ppps{border-color:#58a6ff;color:#58a6ff}
    .cbadge.no{border-color:#f85149;color:#f85149}
    .cbadge.unk{border-color:#1f6feb;color:#388bfd;cursor:pointer}
    .cbadge.unk:hover:not(:disabled){background:#0d2136}
    .cbadge.unk:disabled{opacity:.35;cursor:default}
    .cbadge.life{margin-left:6px;letter-spacing:.3px}
    .cbadge.life.down{border-color:#3d4756;color:#8b98a5}
    .cbadge.life.worn{border-color:#d98ca0;color:#e0a5b5}
    .cbadge.life.booting{border-color:#c9d1d9;color:#f0f6fc;animation:bootpulse 1.2s ease-in-out infinite}
    .cbadge.life.repowered{border-color:#d29922;color:#d29922}
    .cbadge.life.bootfail{border-color:#f85149;color:#f85149;animation:bootfail .5s ease-in-out infinite}
    @keyframes bootpulse{0%,100%{opacity:1}50%{opacity:.3}}
    @keyframes bootfail{0%,100%{background:transparent;color:#f85149}50%{background:rgba(248,81,73,.55);color:#fff}}
    .cbadge.bat.ok{border-color:#3fb950;color:#3fb950}
    .cbadge.bat.warn{border-color:#d29922;color:#d29922}
    .cbadge.bat.low{border-color:#f85149;color:#f85149}
    button.cbadge.bat:hover{background:rgba(255,255,255,.05)}
    /* ── Fill pill — the shared level/duration primitive of the pill language.
       A pill whose background fills left→right, under a centred label. Two modes:
         • LEVEL — width:N% (a static level, e.g. battery charge).
         • TIMED — .timed fills 0→100% over --dur, offset by --el (seconds already
           elapsed) so a mid-phase re-render RESUMES the fill instead of restarting
           it (e.g. an onboarding phase). Colour the fill with a variant class. */
    .fillpill{position:relative;display:inline-flex;align-items:center;justify-content:center;
      box-sizing:border-box;min-height:var(--pill-h);border-radius:var(--pill-r);border:1px solid;
      background:none;overflow:hidden;font:var(--pill-fs) monospace;color:#c9d1d9;
      vertical-align:middle;padding:0 var(--pill-px)}
    button.fillpill{cursor:pointer}
    button.fillpill:hover{filter:brightness(1.18)}
    .fillpill .pfill{position:absolute;top:0;left:0;bottom:0;width:0;background:rgba(120,130,145,.28);transition:width .4s ease;z-index:0}
    .fillpill .plbl{position:relative;z-index:1;display:inline-flex;align-items:center;gap:4px;white-space:nowrap}
    .fillpill.timed .pfill{width:0;animation:pfill var(--dur,30s) linear forwards;animation-delay:calc(-1 * var(--el,0s))}
    @keyframes pfill{from{width:0}to{width:100%}}
    .fillpill.high .pfill{background:rgba(63,185,80,.32)}
    .fillpill.ok .pfill{background:rgba(210,153,34,.30)}
    .fillpill.low .pfill{background:rgba(248,81,73,.34)}
    .fillpill.off .pfill{background:rgba(120,130,145,.28)}
    .fillpill.busy .pfill{background:rgba(88,166,255,.30)}
    /* instances: battery = fixed-width grey-outline gauge; ob = onboard action;
       busy = a running timed phase (blue, like the re-identify pulse). */
    .fillpill.bat{width:68px;border-color:rgba(240,246,252,.55)}
    .fillpill.ob{border-color:#1f6b39;color:#2c8a4c}
    .fillpill.ob:hover{background:#0d1f13}
    .fillpill.busy{border-color:#58a6ff;color:#58a6ff}
    /* Once the initial fill has run out but we're still looking (slow boot /
       pre-charge), the pill pulses instead of filling — same beat as booting. */
    .fillpill.busy.pulsing{animation:bootpulse 1.2s ease-in-out infinite}
    /* Clickable badges are real <button>s so the cursor is a pointer, not a
       text caret; the non-clickable ones stay <span>s. */
    button.cbadge{cursor:pointer}
    button.cbadge.ssh:hover{background:#2a2113}
    button.cbadge.adb:hover{background:#122117}
    /* The flat dot-toggle: a coloured dot + ON/OFF, in the page's language. The
       in-flight EXEC state (added on click, cleared when the row rebuilds
       confirmed) dim-phases the whole toggle amber and grows/shrinks the dot —
       a livelier version of the plain cmd-pulse. */
    .tgl{display:inline-flex;align-items:center;justify-content:flex-start;gap:4px;box-sizing:border-box;width:54px;min-height:var(--pill-h);background:none;border:1px solid;padding:2px 9px 2px 6px;border-radius:var(--pill-r);cursor:pointer;font:var(--pill-fs) monospace;vertical-align:middle;margin-right:3px;transition:background .12s,transform .12s}
    .tgl-on{border-color:#3fb950;color:#3fb950}.tgl-on:hover{background:#0f2a18}
    .tgl-off{border-color:#30363d;color:#6e7681}.tgl-off:hover{background:#161b22}
    .tgl:active{transform:scale(.92);transition:transform 55ms ease-out}
    .tgl:disabled{opacity:.35;cursor:default;pointer-events:none}
    .tgl .dot{transition:transform .2s}
    .tgl.pending{border-color:#58a6ff;color:#58a6ff;animation:tglexec .9s ease-in-out infinite}
    .tgl.pending .dot{background:#58a6ff!important;animation:tgldot .9s ease-in-out infinite}
    @keyframes tglexec{0%,100%{opacity:1}50%{opacity:.4}}
    @keyframes tgldot{0%,100%{transform:scale(1)}50%{transform:scale(2)}}
    .btn{background:none;color:#c9d1d9;border:1px solid #30363d;padding:3px 9px;border-radius:4px;cursor:pointer;font:12px monospace;margin:0 .36em;touch-action:manipulation;-webkit-tap-highlight-color:transparent;transition:background .12s,transform .12s}
    .btn:hover{background:#21262d}
    .btn:active{transform:scale(.92);transition:transform 55ms ease-out}
    .ch{border-color:#3fb950;color:#3fb950}.ch:hover{background:#0f2a18}
    .btn:disabled{opacity:.35;cursor:default;pointer-events:none}
    .btn.ex{border-radius:12px;padding:3px 15px;border-color:#58a6ff;color:#58a6ff}.btn.ex:hover{background:#122132}
    /* A worn row dims but stays. */
    .wr.worn td{opacity:.5}
    .wr.worn:hover td{opacity:.62}
    /* Instant feedback: a clicked action element pulses until the next update
       cycle confirms the new state (which rebuilds the row without this class). */
    .cmd-pending{animation:cmdpulse .8s ease-in-out infinite}
    @keyframes cmdpulse{0%,100%{opacity:1}50%{opacity:.38}}
    /* Failure: switch the pending pulse to a red flash, 3× at double the rate. */
    .cmd-fail{animation:cmdfail .4s ease-in-out 3!important}
    @keyframes cmdfail{0%,100%{background:transparent}50%{background:rgba(248,81,73,.6);border-color:#f85149;color:#fff}}
    .btn.ob{border-color:#1f6b39;color:#2c8a4c}.btn.ob:hover{background:#0d1f13}
    .hidebtn{color:#6e7681;text-decoration:none;font-size:15px;line-height:1;margin-left:6px;cursor:pointer;vertical-align:middle}
    .hidebtn:hover{color:#fff}
    tr.hiddenrow td,.wr.excl td{opacity:.5}
    .lr td{padding:0 12px 8px}
    .log{display:none;background:#010409;border:1px solid #21262d;border-radius:4px;padding:10px;font-size:12px;color:#8b949e;max-height:200px;overflow-y:auto;white-space:pre-wrap;word-break:break-all}
    .log.show{display:block}
    @keyframes bpulse{0%,100%{opacity:1}50%{opacity:.18}}
    @keyframes rpulse{0%,100%{background:transparent}50%{background:rgba(88,166,255,.06)}}
    .wr.refreshing td{animation:rpulse 1.1s ease-in-out infinite}
    /* Hovering a refreshing row must not hide the pulse. A plain `background`
       declaration would lose to :hover, and an !important one beats the
       animation itself (important declarations outrank keyframes) — pinning
       the row and killing the hint. So the hovered row gets its own keyframe
       that pulses *from* the hover colour instead. */
    @keyframes rpulsehover{0%,100%{background:#161b22}50%{background:rgba(88,166,255,.16)}}
    .wr.refreshing:hover td{animation:rpulsehover 1.1s ease-in-out infinite}
    .btn.ex.pulsing{animation:bpulse .85s ease-in-out infinite!important;border-color:#58a6ff!important;color:#58a6ff!important}
    @keyframes pwrwarn{0%,100%{background:transparent}40%{background:rgba(248,81,73,.12)}}
    .wr.pwr-warn td{animation:pwrwarn 1.8s ease-in-out 2}
    /* Phones: stack each row into a slim card — one labelled line per field —
       instead of a wide table that scrolls sideways. The desktop column order
       is the fleet's ground-truth order (port → power → … → watch); a card
       reads better name-first, so the card is a flex column that pulls the
       thumbnail and codename to the top with `order`, and the field labels
       come from :nth-child renumbered to the new column positions. */
    @media (max-width:720px){
      /* One card per screen is expected, so size up for legibility and touch —
         desktop's 11-13px is unreadable on a phone. */
      body{padding:12px;font-size:16px}
      .topbar,.meta{font-size:13px}
      .tblwrap{overflow-x:visible}
      table,tbody,tr,td{display:block;width:auto}
      thead{display:none}
      .hub-hdr td{padding:14px 4px 4px;font-size:13px}
      .wr{border:1px solid #21262d;border-radius:8px;margin:0 0 12px;padding:4px 14px;
          display:flex;flex-direction:column}
      .wr:hover td{background:transparent}
      .wr td{border:none;padding:9px 0;display:flex;justify-content:space-between;
             align-items:center;gap:14px;text-align:right;font-size:16px}
      .wr td:nth-child(4){order:-2;display:block;margin:8px 0 0;padding:0;border:none}  /* thumb, card top */
      .wr td:nth-child(4) .wthumb{width:44px;height:44px}
      .wr td:nth-child(5){order:-1;display:block;text-align:left;font-weight:700;font-size:20px;
                          padding:12px 0;border-bottom:1px solid #161b22;overflow:hidden}  /* codename title */
      .wr td.stats:empty{display:none}                           /* no stats read yet → no blank row */
      .wr td:nth-child(1)::before{content:"Port"}
      .wr td:nth-child(2)::before{content:"Smart"}
      .wr td:nth-child(3)::before{content:"Connection"}
      .wr td:nth-child(6)::before{content:"Stats"}
      .wr td:nth-child(7)::before{content:"Battery"}
      .wr td::before{color:#8b949e;font-size:13px;text-transform:uppercase;
                     letter-spacing:.5px;flex:none;font-weight:400}
      .wr td:nth-child(8){order:1;display:block;text-align:left;padding-top:10px}  /* actions span the card, last */
      /* Bigger, tappable controls (the toggle keeps its fixed 54px width). */
      .wr .btn{font-size:15px;padding:9px 13px;margin:3px .3em}
      .wr .cbadge,.wr .scrn{font-size:14px;padding:3px 9px}
      .lr td{padding:0}
    }
    /* xHCI slot gauge: the resource that actually limits this rig. Quiet
       while there is room, amber approaching the wall, red at it — the last
       state is not a warning but an explanation for devices that enumerate
       and then refuse to configure. */
    #slots{margin-left:10px;opacity:.55;font-size:.92em}
    #slots.warn{opacity:1;color:#d29922}
    #slots.full{opacity:1;color:#f85149;font-weight:600}
  </style>
</head>
<body>
  <div id="stars"></div>
  <div class="topbar"><span id="ts">loading&hellip;</span><span id="slots"></span><span id="ver"></span></div>
  <div id="berr" class="berr"></div>
  <div id="alert" class="alert"></div>
  <div class="hdr">
  <h1><span class="hdim">&#x2728;  &#x22C6;  &#x02DA; </span>&#x2726;<span class="htxt">  asteroid-docking-bay  </span>&#x2726;<span class="hdim"> &#x02DA;  &#x22C6;  &#x2728;</span></h1>
  <p class="meta"><span class="mgrp"><a href="#" id="histlink" class="vtog" onclick="toggleHistory();return false">drain history</a><a href="#" id="hidlink" class="vtog" onclick="toggleShowHidden();return false">all ports</a></span><span class="mgrp"><a href="#" id="reglink" class="mopen" onclick="openRegistry();return false" title="the Fleet Registry &mdash; every watch the rig has ever seen (docked or in orbit), its identity, first/last sighting, and a Log of what changed (kernel, Qt, MACs, resolution) over time. Fleet-wide actions live here too.">fleet registry</a><a href="#" id="btlink" class="mopen" onclick="openBtScan();return false" title="scan for AsteroidOS watches over Bluetooth (they advertise their codename) and pair them &mdash; the first rung of Bluetooth in the Orbit port">scan bt</a><a href="#" id="msglink" class="mopen" onclick="openMsgs();return false" title="every message this session, newest first &mdash; progress, results and errors. Errors stay on screen until dismissed; everything else lands here after it fades, so a message you looked away from is still readable.">messages</a></span><span class="mgrp mpol"><span class="dim">mode</span><a href="#" id="modelink" class="mpref" onclick="toggleMode();return false" title="developer shows everything: diagnostics, drain tests, workbench, wanze, the compile cluster and bootloader steering.&#10;user hides the lab and leaves the fleet: onboarding, charge, flashing, backups, settings, WiFi/BT and orbit.&#10;&#10;A guard rail against clutter and misclicks, not a security boundary — the backend still accepts every op.">developer</a></span><span class="mgrp mpol"><span class="dim">usb</span><a href="#" id="usbpreflink" class="mpref" onclick="toggleUsbPref();return false" title="Fleet USB-mode preference &mdash; how a watch that comes up on its own in the wrong mode is auto-corrected:&#10;&#10;&bull; prefer ADB (standard): a stray SSH watch is switched back to adb &mdash; faster, and how a stock flash enumerates&#10;&bull; prefer SSH: a stray watch is given its own SSH IP so several can run SSH at once &mdash; needed for WiFi/workbench work, but updates are slower&#10;&#10;A watch you switched by hand is left alone. Click to switch.">prefer ADB</a></span></p>
  <div id="sweeplog" style="display:none;position:fixed;right:14px;bottom:14px;width:min(560px,92vw);max-height:60vh;overflow:auto;background:#0d1117;border:1px solid #30363d;border-radius:8px;padding:10px 12px;font:12px monospace;color:#c9d1d9;white-space:pre-wrap;z-index:300;box-shadow:0 6px 30px rgba(0,0,0,.6)"><a href="#" onclick="document.getElementById('sweeplog').style.display='none';return false" style="float:right;color:#6e7681">close</a><a href="#" onclick="sweepSkip();return false" style="float:right;color:#d29922;margin-right:12px" title="give up on the current port's boot-wait and move to the next socket">skip port</a><b style="color:#3fb950">onboard sweep</b>\\n<span id="sweeplogbody"></span></div>
  </div>
  <div class="tblwrap">
  <table>
    <thead><tr>
      <th>Port</th><th class="smtc">Smart</th><th class="connc">Connection</th>
      <th></th><th>Watch</th><th>Stats</th><th class="batc">Battery</th><th class="actc">Actions</th>
    </tr></thead>
    <tbody id="tb"></tbody>
  </table>
  </div>
  <div id="hist" style="display:none"></div>
  <div id="cc" class="cc"></div>
  <div id="menu" class="menu"></div>
  <div id="wimg" class="wimg"></div>
  <div id="regmask" class="regmask" style="display:none" onclick="closeRegistry()"></div>
  <div id="reg" class="regpanel" style="display:none"></div>
  <div id="btmask" class="regmask" style="display:none" onclick="closeBt()"></div>
  <div id="bt" class="regpanel" style="display:none"></div>
  <div id="msgsmask" class="regmask" style="display:none" onclick="closeMsgs()"></div>
  <div id="msgs" class="regpanel" style="display:none"></div>
  <div id="guidemask" class="regmask" style="display:none" onclick="closeGuide()"></div>
  <div id="guide" class="regpanel" style="display:none"></div>
<script>
// USER vs DEVELOPER mode.
//
// A GUARD RAIL, not a security boundary — moWerk's call. The backend still
// accepts every op; this only decides what the page offers. Say so plainly
// rather than implying protection it does not give: flashing is available in
// user mode by design, so a wipe is still two clicks away. What carries that
// safety is arming, not the mode.
//
// What it removes is the LAB: instrumentation and diagnosis. User mode
// operates the fleet; developer mode instruments it.
let uiMode=(function(){try{return localStorage.getItem('adb-mode')||'developer'}catch(e){return 'developer'}})();
function isDev(){return uiMode!=='user';}
function devOnly(html){return isDev()?html:'';}
// The vocabulary layer. User mode is not about danger — it is about a
// newcomer not being handed developer nomenclature. Same data, same controls,
// plain words: ux('ppps','switchable') reads the first in developer mode and
// the second in user mode.
function ux(dev,user){return isDev()?dev:user;}
// Codename -> the product a person actually owns. a-d-b shows codenames
// because they match asteroidos.org and because the MACHINE image is what gets
// flashed — but "lenok" means nothing to someone holding an LG G Watch R.
// Kept here rather than in watch_variants.json: that file is the ground-truth
// exceptions list for hardware sharing ONE image, a different question.
const WATCH_PRODUCT={
  beluga:'OPPO Watch', belugaxl:'OPPO Watch 46mm', catfish:'TicWatch Pro',
  bass:'LG Watch Urbane', carp:'Moto 360 (2015)', dory:'LG G Watch',
  lenok:'LG G Watch R', narwhal:'LG Watch W7', smelt:'Moto 360 (2015)',
  sparrow:'Asus ZenWatch 2', sturgeon:'Huawei Watch', anthias:'Asus ZenWatch',
  pike:'Polar M600', ray:'Fossil Gen 4', firefish:'Fossil Gen 4',
  rubyfish:'TicWatch Pro 3', rover:'TicWatch Pro 3 LTE', sawfish:'Huawei Watch 2',
  skipjack:'TicWatch C2', tunny:'TicWatch E2', hoki:'Fossil Gen 6',
  mooneye:'TicWatch E', swift:'Asus ZenWatch 3', triggerfish:'Fossil Gen 5',
  koi:'Casio WSD-F10', nemo:'LG Watch Urbane 2nd Ed.', minnow:'Moto 360 (2014)',
  rinato:'Samsung Gear 2', sprat:'Samsung Gear Live', tetra:'Sony SmartWatch 3',
  // The Pixel Watch line, from moWerk 2026-08-16. r11 and the LTE variants are
  // not on the rig yet; listed so the first one to dock is named rather than
  // guessed at -- guessing is how sol ended up filed as a Sony.
  r11:'Google Pixel Watch', aurora:'Google Pixel Watch 2',
  eos:'Google Pixel Watch 2 LTE', sol:'Google Pixel Watch 3',
  solius:'Google Pixel Watch 3 LTE'
};
// What to CALL a watch. Developer mode keeps the codename (it is the image
// name, and two units can share one). User mode leads with the product and
// keeps the codename in the tooltip, so nothing is lost — just not shouted.
function watchName(codename){
  if(isDev()||!codename)return codename||'';
  return WATCH_PRODUCT[String(codename).toLowerCase()]||codename;
}
function setMode(m){
  uiMode=(m==='user')?'user':'developer';
  try{localStorage.setItem('adb-mode',uiMode)}catch(e){}
  // One painter, called from here AND at load — the label used to be repainted
  // inline here, so anything added to paintMode applied on refresh but not on
  // an actual toggle.
  paintMode();
  closeMenu();
  if(lastData)render(lastData);
}
function toggleMode(){ setMode(isDev()?'user':'developer'); }
const srcs={};
const chargeEnd={};
// Onboarding in flight, per slot: {t0, dur} — drives the Onboard pill's timed
// fill and the connection-column blink. ONBOARD_SECS is the expected power-on →
// boot → identify window (approximate; the fill caps at full if it overruns and
// clears the moment onboarding finishes).
const onboardStart={};
const ONBOARD_SECS=60;
// Last rendered status payload, so a click can repaint the row's new state
// (onboarding fill, pulsing) INSTANTLY from cache instead of waiting on a slow
// /api/status round-trip.
let lastData=null;
let countdownRunning=false;
let showHidden=false;
const refreshing=new Set();
// Serials seen enumerated on the last render, to flash a row when a watch is
// freshly plugged in. firstStatus suppresses the flash on the initial load.
let seenSerials=new Set();
let firstStatus=true;
function mkhide(slot,excluded){
  return `<a href="#" class="hidebtn" onclick="doHidePort('${slot}');return false" title="${excluded?'un-hide this row':'hide this row'}">${excluded?'&#x2295;':'&#x2296;'}</a>`;
}
// HTML-safe text OR attribute value. The quotes matter: without them a value
// carrying a " ends the attribute it sits in and the rest is parsed as markup.
// Values here are not all ours — a watch supplies its own USB serial, the icecc
// scheduler supplies node hostnames, and a Bluetooth device supplies its
// advertised name over the air.
function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;')
  .replace(/"/g,'&quot;').replace(/'/g,'&#39;')}
// Safe interpolation into a SINGLE-QUOTED JS STRING that itself lives inside an
// HTML attribute — an inline click handler's argument. esc() is NOT enough
// there, and the reason is easy to miss: two parsers run in order. The HTML
// parser decodes
// entities FIRST, so a ' escaped as &#39; is handed to the JS parser as a plain
// quote and closes the string anyway. Escape for JS (backslash) first, then for
// HTML. Written with fromCharCode because this template is a non-raw Python
// string: literal backslashes in it get eaten before the browser ever sees them.
const _BS=String.fromCharCode(92);
function jsq(s){
  return String(s).split(_BS).join(_BS+_BS).split("'").join(_BS+"'")
    .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;');
}
function mkpwr(v){return v===true?'<span class="dot don"></span><span class="on">ON</span>':v===false?'<span class="dot doff"></span><span class="off">OFF</span>':'<span class="dim">---</span>'}
function mksmart(p,slot,dis){
  // Smart = can the port switch VBUS. The cycle IS the test: one click cuts and
  // restores power and records the verdict, so the control lives exactly where
  // its result lands. Untested (?) and a red NO! are BOTH clickable to run it —
  // a NO! is often a physical per-port button holding VBUS on below software, so
  // re-testing after toggling that button clears the verdict without a full
  // re-onboard. A green ppps stays a static pill; routine re-cycling of a
  // working port is the port menu's job.
  if(p.smart===true)return `<span class="cbadge ppps" title="${ux('PPPS — this port switches its own VBUS (per-port power switching)','this socket can switch its own power on and off')}">${ux('ppps','switchable')}</span>`;
  if(p.smart===false)return `<button class="cbadge no"${dis} onclick="pulseSelf(this);doCy('${slot}')" title="${ux('port reads as unable to switch its own VBUS (not smart) — click to re-test, e.g. after toggling the socket physical power button','this socket reads as always-on — click to re-test, e.g. after checking its physical button')}">${ux('NO!','always on')}</button>`;
  return `<button class="cbadge unk"${dis} onclick="pulseSelf(this);doCy('${slot}')" title="smart capability not tested — click to power-cycle the port and detect it">&#x21BA;</button>`;
}
function pulseSelf(el){
  // Give a clicked action button instant feedback while the command is in
  // flight. The status refresh that reflects the new state rebuilds the row
  // (reconcile only rebuilds CHANGED rows) and the fresh button has no pulse —
  // so it self-clears on confirmation. The timeout is only a safety net for a
  // command that changes nothing (a no-op or a failure), where the row is
  // reused and the class would otherwise linger.
  if(!el)return;
  el.classList.add('cmd-pending');
  setTimeout(()=>{try{el.classList.remove('cmd-pending');}catch(e){}},8000);
}
function flashFail(el){
  // Direct feedback that a command FAILED: stop any pending state and flash
  // the element red three times. Used where the backend tells us the action
  // did not take (a port that would not switch, a refused mode switch).
  if(!el)return;
  el.classList.remove('cmd-pending','pending');
  el.classList.add('cmd-fail');
  setTimeout(()=>{try{el.classList.remove('cmd-fail');}catch(e){}},1300);
}
// Port-toggle click: switch to the opposite of the current state. Add the
// animated EXEC state while the command is in flight; on confirm, refresh so
// the row rebuilds into the new state (a brief delay lets the exec animation be
// seen). A refused switch flashes the toggle red.
// The port toggle used to switch VBUS on the click. It is the biggest, most
// obvious control in the row and it is the UNSAFE one: cutting VBUS does not
// stop a running watch — it keeps draining on battery, invisible to the host —
// while the small grey power dot beside it does the graceful watch halt.
// Nothing said which was which.
//
// So the toggle now opens a menu, exactly like the dot does. It offers only
// the two PORT-scope actions, and names their scope so the pair reads as what
// it is: this one moves electricity, the other one talks to the watch.
function pwrMenu(ev,slot,on,noSw,codename,live){
  ev.stopPropagation();
  const cut=on
    ? (live
        ? midanger('po','Power off — cut VBUS','pwrGo(null,"'+slot+'",false)','cut power to a RUNNING watch')
        : mi('po','Power off — cut VBUS',`pwrGo(null,'${slot}',false)`))
    : mi('ch','Power on',`pwrGo(null,'${slot}',true)`);
  openMenu(ev,menuIdent(codename,slot,'port')+
    `<div class="menu-hd">the PORT, not the watch &mdash; VBUS only</div>`+
    grpBox(cut+mi('rb','Cycle power',`doCy('${slot}')`,noSw,'this port cannot switch its own power'))+
    `<div class="menu-hd heldnote">cutting VBUS does not stop a running watch &mdash; it keeps draining on battery. Halt it from the power dot first.</div>`+
    (codename?grpHd('Seat')+
      grpBox(mi('rb',`Moved ${esc(codename)} off &mdash; clear this seat`,`clearSeat('${jsq(slot)}','${jsq(codename)}')`))+
      `<div class="menu-hd heldnote">unbinds ${esc(codename)} from this port so the next watch here is onboarded fresh. Use it when you physically moved the watch and the replacement has not shown up on its own. Nothing is powered or erased &mdash; reversible.</div>`:''));
}
function pwrGo(el,slot,want){
  if(el&&el.classList.contains('pending'))return;
  const on=(want!==undefined)?want:(el?!el.classList.contains('tgl-on'):true);
  if(el)el.classList.add('pending');
  fetch((on?'/api/on/':'/api/off/')+_api(slot),{method:'POST'}).then(r=>r.json()).then(d=>{
    // A REFUSAL is not a quiet no. The backend returns {ok:false, error} when
    // it declines a power command -- the watch is held, or the xHCI slot pool
    // is full -- and this handler used to test only `confirmed`, which a
    // refusal does not carry. So the click fell through to the refresh and the
    // page said nothing at all: moWerk pressed power-on for sawfish four times
    // and watched it stay off, with the reason sitting in the response body
    // each time (2026-11-16). The cycle handler two functions down always got
    // this right; only this one dropped it.
    if(d&&d.ok===false){
      if(el)flashFail(el);
      toastErr(d.error||'the port refused that command');
      return;
    }
    if(d.confirmed===false){if(el)flashFail(el);_pwrFlash(slot);return;}
    setTimeout(refresh,700);
  }).catch(()=>{if(el)flashFail(el);toastErr('power command did not reach the rig');});
  setTimeout(()=>{try{if(el)el.classList.remove('pending');}catch(e){}},8000);
}
function connPill(serial){
  // The connection cell carries the id; flash the badge INSIDE it, not the whole
  // cell, so a failed switch reddens only the pill.
  const td=serial?document.getElementById('conn-'+serial):null;
  return td?(td.querySelector('.cbadge')||td):null;
}
// The power symbol as a stroked ionicon (the same style AsteroidOS uses), not
// the ⏻ Unicode glyph — thinner, crisp at any scale, and centred by its viewBox.
const POWERSVG='<svg class="pwri" viewBox="0 0 512 512" fill="none" stroke="currentColor" stroke-width="38" stroke-linecap="round" stroke-linejoin="round"><path d="M378.09 92.42a201.31 201.31 0 11-244.18 0"/><path d="M256 32v192"/></svg>';
function pdot(p){
  // Power state as the first Stats dot: the power icon in a circle, recoloured
  // by what we can positively assert. green = powered (the port is delivering
  // power); grey = safely down (a confirmed graceful shutdown, port off, not
  // draining); orange = ambiguous (off with no graceful-shutdown marker — a raw
  // port cut that could equally be off or still running on battery).
  const st=p.power===true?'on':(p.lifecycle==='down'?'down':'amb');
  const tip=(st==='on'?'powered — the port is delivering power'
    :st==='down'?'safely powered down — gracefully halted, port off, not draining'
    :'power state ambiguous — port off with no graceful-shutdown marker; could be off, or still running on battery after a raw cut')
    +' · click for power actions';
  const slot=p.slot_loc+':'+p.port;
  const clk=`menuPwr(event,'${slot}',${p.adb==='fastboot'},${!!p.charging_active},${!!(p.drain&&p.drain.active)},${p.power===true},${p.smart===false},'${jsq(p.codename||'')}')`;
  return sdot(st==='on'?'on':st==='down'?'dim':'warn',POWERSVG,tip,clk);
}
// A watch under an operation lock: a long transfer owns it, and every action on
// it is refused until the lock releases or expires. Without this the row looks
// completely ordinary and the refusals only arrive after something is clicked —
// which reads as the UI being broken rather than the watch being busy.
// A wanze run renders its own pill in the connection column, so it is not
// repeated here.
function mkheld(p){
  if(!p.held||p.held.kind==='wanze')return '';
  const since=p.held.since?` since ${fmtAge(p.held.since)} ago`:'';
  const note=p.held.note?` — ${esc(p.held.note)}`:'';
  return `<span class="cbadge held" title="held for ${esc(p.held.kind)}${since}${note}; actions on this watch are refused until it is released or expires">held: ${esc(p.held.kind)}</span>`;
}
function mklife(p){
  // Worn (off-rig via the wear toggle) is a marker on the name, so it keeps its
  // own pink pill beside the codename; the power state lives in the Stats dot.
  return p.lifecycle==='worn'?`<span class="cbadge life worn" title="worn — off the rig via the wear toggle; port held for re-docking">worn</span>`:'';
}
// The fill pill — the shared level/duration primitive (battery, onboarding, …).
// `fill` is a percent 0-100 (a LEVEL), or {dur, el} for a TIMED fill that animates
// 0→100 over `dur` seconds, resumed `el` seconds in so a re-render mid-phase does
// not restart it. `variant` adds width/colour classes (bat/high/ok/low/off/busy/
// ob). Renders a <button> when o.click is given, else a <span>.
function fillPill(variant,fill,inner,o){
  o=o||{};
  const timed=(fill&&typeof fill==='object');
  const cls='fillpill'+(variant?' '+variant:'')+(timed?' timed':'');
  const outStyle=timed?` style="--dur:${fill.dur}s;--el:${(fill.el||0).toFixed(1)}s"`:'';
  const fillStyle=timed?'':` style="width:${Math.max(0,Math.min(100,fill||0))}%"`;
  const t=o.title?` title="${esc(o.title)}"`:'';
  const tag=o.click?'button':'span';
  const clk=o.click?` onclick="${o.click}"`:'';
  return `<${tag} class="${cls}"${outStyle}${t}${clk}><span class="pfill"${fillStyle}></span><span class="plbl">${inner}</span></${tag}>`;
}
function batBand(v,lo,hi){return v==null?'':(v<lo?'low':v<=hi?'ok':'');}
function batPill(p,cls,inner,title){
  // The battery cell as a pill: the charge percent, plus one line of appended
  // detail (charge state, drain rate, …) in dim — like the mode badges carry
  // the serial/IP. Clicking opens the Battery Info window; a watch with no
  // serial (never seen) is a plain non-clickable pill.
  const t=title?` title="${esc(title)}"`:'';
  if(!p.serial)return `<span class="cbadge bat ${cls||''}"${t}>${inner}</span>`;
  return `<button class="cbadge bat ${cls||''}" onclick="openBI('${jsq(p.serial)}','${jsq(p.codename||p.serial)}',event)"${t}>${inner}</button>`;
}
function fmtAge(ts){
  // Compact "how long ago" for a last-live timestamp (seconds since epoch).
  if(!ts)return '';
  const s=Math.max(0,Math.floor(Date.now()/1000-ts));
  if(s<3600)return Math.floor(s/60)+'m';
  if(s<86400)return Math.floor(s/3600)+'h';
  return Math.floor(s/86400)+'d';
}
function mkbatCell(p,lo,hi){
  // Prefer the live reading; when the watch is off the bus fall back to the
  // last-seen value shown stale (amber) with its age, not a blank cell.
  // A battery gauge: a fixed-width cell with a fill that grows left→right by
  // charge level. Light grey by default; the fill is coloured by the real
  // charge (red/amber/green) ONLY when the watch is connected. Offline shows
  // the last level in grey — a level, not a colour claim. The charge STATE is
  // carried by the Stats charge dot, so it is not repeated here.
  const connected=p.battery!=null;
  const pct=connected?p.battery:p.battery_cached;
  if(pct==null)return '<span class="dim">&mdash;</span>';
  const band=connected?(batBand(p.battery,lo,hi)||'high'):'off';
  const age=fmtAge(p.last_live_ts);
  const tip=connected?'battery — click for details'
    :('watch off the bus — last reading'+(age?' '+age+' ago':''));
  const clk=p.serial?` onclick="openBI('${jsq(p.serial)}','${jsq(p.codename||p.serial)}',event)"`:'';
  return fillPill('bat '+band, Math.max(0,Math.min(100,pct)), pct+'%',
    {title:tip, click:p.serial?`openBI('${jsq(p.serial)}','${jsq(p.codename||p.serial)}',event)`:''});
}
function mkthumb(p){
  // Product photo thumbnail; removes itself if the watch has no image (404).
  if(!p.codename)return '';
  const g=p.geometry||{};
  const oc=`openWatchImg('${esc(p.codename)}','${esc(p.serial||'')}',event,${g.round?1:0},'${g.resolution?esc(g.resolution):''}')`;
  // Wrapped so a cut-out product image gets a black fill behind its
  // transparent screen — otherwise the row would shine through the hole.
  return `<span class="thumbwrap"><img class="wthumb" loading="lazy" alt="" onload="onThumbLoad(this,'${esc(p.codename)}',${g.round?1:0})" onerror="this.closest('.thumbwrap').remove()" src="/api/watch-image/${encodeURIComponent(p.codename)}" onclick="${oc}"></span>`;
}
function onThumbLoad(img,codename,round){
  // Fill the transparent screen with black in the row thumbnail (once cut),
  // clipped to a circle for round screens so no black corners leak.
  const box=holeFor(codename,img), wrap=img.closest('.thumbwrap');
  if(!box||!wrap)return;
  const f=document.createElement('div'); f.className='thumbfill';
  const pct=v=>(v*100).toFixed(2)+'%';
  f.style.cssText=`left:${pct(box.x)};top:${pct(box.y)};width:${pct(box.w)};height:${pct(box.h)}`+(round?';border-radius:50%':'');
  wrap.insertBefore(f,img);
}
const ICONS={bug:'<g fill="none" stroke="currentColor" stroke-width="40" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="256" cy="312" rx="104" ry="138"/><ellipse cx="256" cy="134" rx="54" ry="44"/><path d="M222 104 L162 46"/><path d="M290 104 L350 46"/><path d="M154 240 L52 196"/><path d="M152 312 L42 312"/><path d="M154 384 L52 428"/><path d="M358 240 L460 196"/><path d="M360 312 L470 312"/><path d="M358 384 L460 428"/></g>',watch:'<path d=\"M127.9 376c0-2 .7-4 2.2-5.5 3.1-3.2 8.1-3.3 11.3-.2 20.9 20 46.8 30.8 79.3 32.8 19 1.2 27.1 5.8 35 10.3 9.3 5.3 18.9 10.7 54.2 10.7 71.7 0 122-59.2 122-132v-56c0-24.7-3-48.9-16.1-69.8-12.8-20.4-26.9-37-48.3-47.9-3.9-2-5.5-6.8-3.5-10.8 2-3.9 6.8-5.5 10.8-3.5 24 12.2 40.2 30.8 54.6 53.6 14.8 23.5 18.5 50.6 18.5 78.3v56c0 81.6-57.5 148-138 148-39.4 0-51.4-6.8-62-12.8-7.2-4.1-12.8-7.3-28.2-8.2-36.4-2.3-65.6-14.4-89.3-37.2-1.6-1.6-2.5-3.7-2.5-5.8z\"/><path d=\"M272.7 402c0-.4 0-.9.1-1.3.7-4.4 4.8-7.3 9.2-6.6 35.5 5.8 66.1-2.4 88.5-23.9 3.2-3.1 8.3-2.9 11.3.2 3.1 3.2 2.9 8.3-.2 11.3-26.2 25.1-61.5 34.8-102.1 28.1-4-.6-6.8-4-6.8-7.8zM64 292v-56c0-27.7 3.8-54.8 18.5-78.3 14.3-22.8 30.6-41.4 54.6-53.6 3.9-2 8.8-.4 10.8 3.5s.4 8.8-3.5 10.8c-21.4 10.9-35.5 27.5-48.3 47.9-13.2 20.8-16.2 45-16.2 69.7v56c0 34.8 9 70.1 38.8 96.9 30.3 27.4 71 43.1 111.6 43.1 4.4 0 8 3.6 8 8s-3.6 8-8 8c-44.5 0-89-17.2-122.3-47.2-33.1-29.9-44-69.5-44-108.8z\"/><path d=\"M375.3 129c-1.9.6-3.9 1-6.1 1-10.5 0-19-8.5-19-19s8.5-19 19-19c5.7 0 10.7 2.4 14.2 6.3-3-19.4-19.8-34.3-40-34.3h-175c-19.6 0-36.1 14-39.8 32.7 3.4-3 7.8-4.7 12.6-4.7 10.5 0 19 8.5 19 19s-8.5 19-19 19c-1.5 0-2.9-.2-4.3-.5 7.4 8.9 18.8 14.5 31.5 14.5h175c12.9 0 24.6-5.8 31.9-15zm-98.1-25c0-14.9 12.1-27 27-27s27 12.1 27 27-12.1 27-27 27c-14.7 0-27-12.1-27-27z\"/>',batterydead:'<path d=\"M384 144H80c-17.6 0-32 14.4-32 32v160c0 17.6 14.4 32 32 32h304c17.6 0 32-14.4 32-32V176c0-17.6-14.4-32-32-32zm16 192c0 8.8-7.2 16-16 16H80c-8.8 0-16-7.2-16-16V176c0-8.8 7.2-16 16-16h304c8.8 0 16 7.2 16 16v160zm32-135.4v110.8c19.1-11.1 32-31.7 32-55.4s-12.9-44.3-32-55.4z\"/>',flash:'<path d=\"M302.7 64 143 288h95.8l-29.5 160L369 224h-95.8l29.5-160z\"/>',moon:'<path d=\"M246.9 64c-12.6 1.4-24.9 4-36.6 7.7C132.4 96.4 76 169.3 76 255.4 76 361.8 162 448 268.2 448c58.7 0 111.2-26.4 146.5-67.9 8.1-9.5 15.2-19.8 21.4-30.8-11.4 2.8-23.1 4.5-35 5.1-2.9.1-5.9.2-8.8.2-48.4 0-94-18.9-128.2-53.2-34.3-34.3-53.1-80-53.1-128.5 0-27.6 6.1-54.3 17.7-78.5 4.9-10.7 11-20.9 18.2-30.4z\"/>',trend:'<path d=\"M472 128H360c-4.4 0-8 3.6-8 8s3.6 8 8 8h92L287.6 308.4l-83.9-84c-1.5-1.5-3.5-2.3-5.7-2.3-2.1 0-4.2.8-5.7 2.3L34.1 382.6c-1.6 1.6-2.1 3.7-2.1 5.9 0 2.1.6 3.9 2.1 5.5 1.6 1.6 3.6 2.3 5.7 2.3 2 0 4.1-.8 5.7-2.3L198 241.3l83.9 84c3.1 3.1 8.2 3.1 11.3 0L464 156v92c0 4.4 3.6 8 8 8s8-3.6 8-8V136c0-4.4-3.6-8-8-8z\"/>'};
function svgicon(n){return `<svg class="svgi" viewBox="0 0 512 512">${ICONS[n]}</svg>`;}
function sdot(cls,inner,title,click){
  return `<span class="sdot ${cls}"${title?` title="${title}"`:''}${click?` onclick="${click}"`:''}>${inner}</span>`;
}
function mkstrip(p,wearH){
  let out='';
  // 0. power state — first, so it reads at the same spot on every row.
  if(p.codename)out+=pdot(p);
  const biClk=p.serial?`openBI('${jsq(p.serial)}','${esc(p.codename||'')}',event)`:'';
  const slot=p.slot_loc+':'+p.port;
  const wearClk=`menuWear(event,'${slot}',${!!(p.drain&&p.drain.active)},'${jsq(p.serial||'')}',${p.wear?1:0},'${jsq(p.codename||'')}')`;
  // 1. wearable verdict from the last drain test; an untested watch shows a
  //    grey "?" (like the battery-graph dot is grey with no history yet).
  //    Clicking it opens the drain-test / wear actions.
  // Developer mode only. The drain test lives in the Workbench, which user
  // mode does not expose, so this dot advertised a feature with no way in —
  // and its click target is the drain/wear menu. A "?" inviting a click that
  // leads nowhere is worse than no dot (moWerk, reviewing user mode).
  const dl=p.drain_last;
  if(isDev()){
    if(dl&&dl.est_h!=null){
      const ok=dl.est_h>=wearH;
      const when=new Date(dl.ts*1000).toLocaleDateString();
      const tip=`holds ~${fmtDur(dl.est_h)} standby (100&rarr;15%, drain test ${when})`+(ok?' — wearable':` — below ${wearH}h: battery swap candidate`)+' · click for drain/wear';
      out+=sdot(ok?'on':'err',svgicon(ok?'watch':'batterydead'),tip,wearClk);
    }else if(p.codename){
      out+=sdot('dim','?','never drain-tested — click to run a drain test',wearClk);
    }
  }
  // 2. the connection shame badge — reconnects since this port was last
  //    powered. A clean dock enumerates ONCE and reads 0; every count above
  //    that is the link dropping and recovering, which is the difference
  //    between "that cradle feels flakey" and a number. Replaces the old
  //    battery-graph dot, whose panel is reachable from the gauge anyway and
  //    which duplicated the Control Center's battery tab.
  if(p.codename||p.flaps){
    const n=p.flaps||0;
    // Clamped to one digit so a second numeral cannot break the circle; the
    // tooltip always carries the true count.
    const shown=Math.min(n,9);
    const cls=n===0?'on':(n<6?'warn':'err');
    const tip=n===0
      ?'connection steady — no reconnects since this port was last powered'
      :`${n} reconnect${n===1?'':'s'} since this port was last powered — the link keeps dropping and coming back. Suspect the cradle, cable or contacts before the watch.`;
    out+=sdot('flaps '+cls,String(shown),tip,biClk);
  }
  // 3. charge state — last of the dots, because it only appears conditionally:
  //    an active dock op (charging = yellow bolt on a green disc; drain test =
  //    a dim pulse), else the watch-side charge state (ground truth). Like the
  //    gauge and graph dot, clicking it opens Battery Info.
  if(p.charging_active){
    out+=sdot('chg',svgicon('flash'),'charging to target',biClk);
  }else if(p.drain&&p.drain.active){
    out+=sdot('drain',svgicon('batterydead'),'drain test running',biClk);
  }else if(p.adb==='device'&&p.charge_status){
    const cs=p.charge_status;
    if(cs==='Charging')out+=sdot('on',svgicon('flash'),'charging (delivered power confirmed)',biClk);
    else if(cs==='Full')out+=p.wanze
      ?sdot('on',svgicon('bug'),'battery full &mdash; wanze detected',biClk)
      :sdot('on','&#10003;','battery full',biClk);
    else if(cs==='Discharging')out+=sdot('err','&#8595;','DISCHARGING while docked — on ADB but not taking charge (dirty contact / bad cable)',biClk);
  }
  // 4. last-seen age when the watch is off the bus — plain trailing text.
  if(p.adb!=='device'&&p.last_live_ts){
    const age=fmtAge(p.last_live_ts);
    out+=p.wanze_known
      ?sdot('warn wanze',svgicon('bug'),`wanze present, last seen ${age}`,biClk)
      :`<span class="lastseen" title="last live ${age} ago">${age}</span>`;
  }
  return out?`<span class="strip">${out}</span>`:'';
}
function sparkSvg(pts,marks,wide){
  const W=wide?520:260,H=wide?110:90,pad=6;
  const ts=pts.map(p=>p.ts),t0=Math.min(...ts),t1=Math.max(...ts),tr=(t1-t0)||1;
  const x=t=>pad+(t-t0)/tr*(W-2*pad),y=v=>pad+(100-v)/100*(H-2*pad);
  const d=pts.map((p,i)=>(i?'L':'M')+x(p.ts).toFixed(1)+' '+y(p.pct).toFixed(1)).join(' ');
  // Red verticals where the record goes dark: explicit power-off/wear marks
  // plus any silent gap over 6h between samples (missing data, not a trend).
  let vl='';
  const seen=new Set();
  const vline=(t,ttl)=>{const xx=x(t).toFixed(1);if(seen.has(xx))return;seen.add(xx);
    vl+=`<line x1="${xx}" y1="${pad}" x2="${xx}" y2="${H-pad}" stroke="#f85149" stroke-width="1" stroke-dasharray="2,2"><title>${ttl}</title></line>`;};
  (marks||[]).forEach(m=>{if(m.ts>=t0&&m.ts<=t1)vline(m.ts,m.kind==='wear'?'worn off-rig':'powered off');});
  for(let i=1;i<pts.length;i++)if(pts[i].ts-pts[i-1].ts>6*3600)vline(pts[i-1].ts,'gap: no data '+((pts[i].ts-pts[i-1].ts)/3600).toFixed(0)+'h');
  return `<svg class="spark-svg${wide?' spark-wide':''}" viewBox="0 0 ${W} ${H}"${wide?'':` width="${W}" height="${H}"`}><path d="${d}" fill="none" stroke="#58a6ff" stroke-width="1.5"/>${vl}</svg>`;
}
// Battery history for the Battery tab: fetched once when the tab opens and
// stored per serial, so the Battery body can append the chart at its foot.
const biHist={};
function biHistFetch(serial){
  fetch('/api/watch/'+encodeURIComponent(serial)+'/timeline').then(r=>r.json()).then(d=>{
    if(ctlSerial!==serial)return;
    biHist[serial]=d;
    if(ctlTab==='bat'&&ctlCache[serial])renderControl(ctlCache[serial]);
  }).catch(()=>{});
}
function mkport(p,slot){
  // Click the port label to set its physical socket number (sX). Ports sort by
  // socket, so mapping sockets as you power ports up reorders the rows into the
  // rig's physical layout.
  const clk=slot?` onclick="doSetSocket('${slot}',${p.socket!=null?p.socket:"''"})" style="cursor:pointer" title="click to set this port's physical socket number (sorts the rows)"`:'';
  let s = p.socket!=null
    ? `<span${clk}><b style="color:#c9d1d9">s${p.socket}</b> <span class="dim" style="font-size:10px">p${p.port}</span></span>`
    : `<span${clk} class="dim">p${p.port} <span style="font-size:9px;opacity:.5">+s</span></span>`;
  if(p.excluded) s = `<span class="err" title="${esc(p.excluded)}">avoid</span> ` + s;
  return s;
}
function doSetSocket(slot,cur){
  const v=prompt('Physical socket number for this port (blank to clear):',cur!==''&&cur!=null?cur:'');
  if(v===null)return;
  fetch('/api/socket/'+_api(slot)+'?n='+encodeURIComponent(v.trim()),{method:'POST'})
    .then(r=>r.json()).then(d=>{if(d&&d.ok===false)alert('Could not set socket: '+(d.error||'unknown'));refresh();});
}
const AOSLOGO='<svg viewBox="0 0 2000 2000" width="13" height="13" style="vertical-align:-2px;margin-right:5px" shape-rendering="crispEdges" xmlns="http://www.w3.org/2000/svg"><defs><rect id="T" width="2" height="2"/></defs><g transform="matrix(100 100 -100 100 1000 0)"><g><use href="#T" style="fill:#be3729"/><use href="#T" id="b" x="2" style="fill:#dc2919"/><use href="#T" id="c" x="4" style="fill:#e54b3a"/><use href="#T" id="d" x="6" style="fill:#e56934"/><use href="#T" id="e" x="8" style="fill:#e57c21"/></g><g transform="translate(-2,2)"><use href="#b"/><use href="#c"/><use href="#T" id="f" x="10" style="fill:#e58a21"/></g><g transform="translate(-4,4)"><use href="#c"/><use href="#e"/><use href="#T" id="g" x="12" style="fill:#f19a11"/></g><g transform="translate(-6,6)"><use href="#d"/><use href="#e"/><use href="#f"/><use href="#T" id="h" x="14" style="fill:#f0ae0e"/></g><g transform="translate(-8,8)"><use href="#e"/><use href="#f"/><use href="#g"/><use href="#h"/><use href="#T" x="16" style="fill:#f0c30e"/></g></g></svg>';
const USB_SSH_IP='192.168.2.15';
// Jolla's mark, for SailfishOS devices. Inlined as a data URI rather than
// fetched: the rig is frequently offline and the UI must never depend on a
// remote host to render a row. 26px for a 13px slot, so it stays sharp.
//
// This is the exception to the no-vendor-logos note in mkadb, and it is an
// exception about the VENDOR, not about the rule. That note is right that a
// trademarked mark beside the AsteroidOS one can read as an affiliation, and
// Google's marks stay out for exactly that reason. Jolla's posture is the
// opposite: the community uses the mark freely and Jolla encourages it
// (moWerk, who is in that community and asked for it here). Permission is a
// fact about the holder, not something this file can reason its way to.
const JOLLALOGO='<img src="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABoAAAAaCAYAAACpSkzOAAAFl0lEQVR42oWWS2xdVxWGv7X2Pue+7/UjduLgoDYiEAQIIRplQCGkDzGAARJyRSvohBRKVQEDGICESgCJlxAIyoAJSAShKgYmSAUpKVZ5VqJKqqatAKWkpHabGL9i33t97zln78XgOonj2M2e7se311r/v/YWthtmMjWNTt8nAeAjc6u7ev38vUi8XUKcNJGUCKrggADEbY4RNLpKRfPO2l9l6+RjZnpcJALc8/LlO8WnDwN3qciEJCmiigAC5BjdaJRFSEWwrfeNEd+s0L80/6TfPDFl5o6LhCMvXNhTbox8H6cPuHKZotMhZplZnkeH0YuwbsYer3yoVmI+BP7eySkp2GaaSDDMiUnXb4ZMi4QPvvjq4bTZesJVq7dly0sx9LoGoioiAu5KgNtSx8eHKxwsJbSc8sjsMokIwkaoVyMCRMRFQf2mdIW7//naIVern1KnjWxpsRBVD4ICBdCPxoMjVT4xXOVnSx2yCK9kBRfzwJhXgrHjUB4zBbj3/OvjWq78Rp02Qre7ARlcMDMjAb490eKzozW+Nb/KieUu+1LHmfWclt4IUQYi2SwAnXoHclwkWpQfJc3mvqLTKRC5ltIIeBG+ON7g7WXP4wttfrfaY1/iCAavFYGA4WVwOEAnGsshktt1mADc+6/XD2u98UzsrQeur8cByyHy6K46VRUaqvxgoU03Ro6N1DhaL/HfLPCTxTb/7hc4gaYqB0qeo/USL67nYca8q/S6v/UApvoFVyoRB4XnespgMnHsTz2/Wuky1arQVOG7E0O81Cv4zOwK7yp7Ht1VZyVEyiKMemU5RJ5bzznXyymVE6IZ/u6XZkcRuafodMBwV2MVBhK+s5JyqQic7xfsSx1fHm/wi6Uup9t9vMClQulH462pZ6bT5+dLfS5kgdyMiioVGQjJo3rIpemumGWGyA0Gjma0VDHgQhaYyyNzeeDXV9Z5ZyXh2EiNvYljeqXLXzoZhRkVFWoqCELYkDiAF3W3S5JieR431RMDEhEuZAWHqgktJ3xvfo2v72lybLTG4WrKpTzw+fk1ABoqiAjRrrejzWpXUd4kutXSg0U1Fc6u55jBx1oVLuaBr11e5f6hCh745uU1Wk5oqBCBYLCTldRE0p1MNogKfrjQ5qOtCu+vpczlgU/PrlBR4f7hCitv5NJBbwCzQrnFsrII80XkO/NrHN/T5N3lhJUQeXyhzYebZeob0ex0gAgYOveGIDaegLoK57OCuTzw1d1NJhLHK1kgGOz1jswM2X67WDSE+PwtQVdhQ6q8mgee7vR5YKhKjqECXTN0B4yoaljvZhCfvSVIgNyM8UQZUuXJ1R4jTnhPJWUtGHN5IJWbRWBYcNWaWQhnT71l4oVbgpxAOxrvq5Y428sRGfS+B4er/GGtt1PKEMM0ScTMfny10e4MAbrR2J967qgmnFzp8tBIjQ/USvytk/HnTnZN2lte1uDrDZ8tLp4ZObD7CczUb5cqlYFi2nFQ5EdGa/x+tceXxhrcUU35xuVVTrX7NHXg/hu/GxY1SSQUeV8SPjUtEqZOnnR+K6RvRjcYqQhvK3m+srvBmFO8CAtF4JMXl/hfEWltB4kxqPfqKhXJl5cfOn1w73NTJ81N3yfB3wiBAyXPXfUS496xL3H8Jys40ck4t54zmwfqqlshZmYmEH2j6S0UvWxl8eGnDk6eODJjfvqoFAAeMMOCiAQzQ4ErIfKndp/zWWA1RJwMjDvslAgUXOs1IqrqazXRJNWi030mdNufe+rg5D+OzMz4pzcgGyArJ7Wyy/LC1bzjZYNzfaPkSpRrwtiGriKGXXsVZeD4GAn9Xj/2+88W3c5PT+8f+yVgGx+dYnNavUX7Y762PhmyXox9U4cwJIMGGbCb6jDoXRTiZdYked5Uzpx68/C5Lf/Cm7b9H8HFqTN06kKoAAAAAElFTkSuQmCC" width="13" height="13" alt="" style="vertical-align:-2px;margin-right:5px">';
// SailfishOS reports its release in the name ("Sailfish OS 5.1.0.11
// (Pispala)"), so match the substring — mirrors watchctl.is_sailfish.
function isSfos(os){return /sailfish/i.test(os||'');}
// Which mark belongs to this OS, if any.
function osLogo(os){return os==='asteroidos'?AOSLOGO:(isSfos(os)?JOLLALOGO:'');}
// The SSH pill is a special case, because the OS is usually UNKNOWN there:
// detection runs over adb, and a watch in developer mode is offering ssh
// INSTEAD of adb. Until SailfishOS arrived that did not matter, since
// usb_moded is AsteroidOS-only and ssh mode therefore implied an AsteroidOS
// watch — which is why this badge hardcoded the asteroid logo and was right
// to. Now ssh is also how a Jolla phone connects, so the mark follows a
// POSITIVE identification and otherwise falls back to the old assumption.
// Guessing wrong here is cheap and guessing nothing is not: a pill with no
// mark reads as an unsupported device.
function sshLogo(os){return isSfos(os)?JOLLALOGO:AOSLOGO;}
// Text, not logos — see the note in mkadb. Keys match watchctl.WEAR_BRANDS.
const WEAR_SHORT={'WearOS':'WO','AndroidWear':'AW'};
const WEAR_LONG={'WearOS':'Wear OS','AndroidWear':'Android Wear'};
// A watch offering adb AND its own network link at once. Worth its own mark:
// it is the one state where "switch to ssh" is not merely unnecessary but
// destructive, and where ssh needs no address at all.
function ncmBadge(p){
  // ONLY the dead gadget earns a pill of its own: it is an error state, it is
  // rare, and it carries advice the connection badge cannot. NCM is a normal,
  // healthy state on newer watches, so it rides INSIDE the connection badge
  // (see mkadb) rather than adding a second pill and a taller row to every
  // modern watch on the rig.
  if(!p.gadget_dead)return '';
  return ` <span class="cbadge err" title="${ux('mass-storage-only gadget: no adb, no network. A port CYCLE cannot fix this - the composition is wrong, not the enumeration. Only a reboot recovers it.','this watch is offering nothing usable - it needs a reboot, not a power cycle')}">${ux('DEAD GADGET','needs reboot')}</span>`;
}
// The mark itself: white against the badge's own colour, so it reads as an
// addition to the connection rather than a separate status.
function ncmTag(ncm){
  if(!ncm)return '';
  return `<span class="ncmtag" title="${ux('CDC-NCM: adb and ssh are live on ONE gadget. ssh reaches this watch at its IPv6 link-local, with no address assigned at either end. Do NOT switch its USB mode - these kernels have no rndis and the switch lands in a charging-only fallback.','this watch also offers a network connection, not just data')}">+NCM</span>`;
}
function mkadb(adb,fbprod,os,serial,sshIp,name,ncm){
  const nm=esc(name||serial||'');
  if(adb==='orbit'){
    // The watch is off its cradle but reachable over the air. Neither
    // connected nor absent, so it says what it is rather than showing the
    // blank of a port with nothing on it -- everything that does not need a
    // cable still works, and the port is still this watch's home.
    return `<button class="cbadge wifi" onclick="openNC('${jsq(serial||'')}','${nm}',event,'','orbit')" `+
      `title="${ux('off the cradle and reachable over WiFi — readings, Control Center and settings work; flashing and power do not','this watch is away from its dock but reachable over WiFi')}">`+
      `&#x1F6F0; ${ux('in orbit','in orbit')}</button>`;
  }
  if(adb==='device'){
    // Clicking the badge opens the Network Center (addresses, links, the USB
    // mode toggle) rather than switching mode inline — an inline toggle here
    // was too easy to misclick. A real <button> for the pointer cursor; a
    // known non-AsteroidOS watch (e.g. WearOS) stays a plain status span.
    // Shows the serial — the ADB address — mirroring the SSH pill's IP.
    // `known` means a FOREIGN os we only read — it drops the row to a plain
    // span with no Network Center. SailfishOS is supported, so it is not
    // foreign: it keeps the button, like AsteroidOS.
    const known=os&&os!=='asteroidos'&&!isSfos(os)&&os!=='unknown';
    const logo=osLogo(os);
    const ser=serial?` <span class="dim">${esc(serial)}</span>`:'';
    // Stock-Android watches get a two-letter brand prefix instead of a vendor
    // logo. Google's marks are trademarked and their logos are copyrighted, so
    // shipping one — especially in the same slot as the AsteroidOS logo, which
    // would read as an affiliation between the two systems — needs permission
    // we do not have. Naming the OS in text is referential use and needs none.
    const brand=WEAR_SHORT[os]||'';
    const ttl=`ADB mode${os==='asteroidos'?' — AsteroidOS':(isSfos(os)?' — '+esc(os):(known?' — '+esc(WEAR_LONG[os]||os):''))}`;
    if(!known&&serial)
      return `<button class="cbadge adb" onclick="openNC('${jsq(serial)}','${nm}',event,'${jsq(sshIp||'')}','device')" title="${ttl} — click for network details">${logo}${ux('ADB','connected')}${ncmTag(ncm)}${ser}</button>`;
    return `<span class="cbadge adb" title="${ttl}">${logo}${brand?brand+' ':''}${ux('ADB','connected')}${ncmTag(ncm)}${ser}</span>`;
  }
  if(adb==='ssh'){
    // An allocated address is one a-d-b handed out and can reach. WITHOUT one
    // we do not have an address at all: the watch is expected on the shared
    // default, but that is an assumption we have not verified, and printing it
    // would make a broken row look exactly like a working one. So this state
    // is rendered as what it is — an error — and the guess stays in the
    // tooltip where it is labelled as a guess.
    if(sshIp)
      return `<button class="cbadge ssh" onclick="openNC('${jsq(serial||'')}','${nm}',event,'${jsq(sshIp)}','ssh')" title="SSH/developer USB mode at ${esc(sshIp)} (its own address)${isSfos(os)?' — '+esc(os):''} — click for network details">${sshLogo(os)}${ux('SSH','connected')}${isDev()?` <span class="dim">${esc(sshIp)}</span>`:''}</button>`;
    return `<button class="cbadge ssh noaddr" onclick="openNC('${jsq(serial||'')}','${nm}',event,'','ssh')" title="Enumerated in SSH/developer mode but a-d-b has NO usable address for it, so no command can reach it. It was never given an address of its own, so it should be on the shared default ${USB_SSH_IP} — but that is unverified, and it has not answered there. Typically the host has not completed DHCP on this link (check that the interface got an IPv4 address), or another watch is shadowing the shared address.">${sshLogo(os)}${ux('SSH','connected')} <b>${ux('no address','not reachable')}</b></button>`;
  }
  if(adb==='fastboot'){const l=fbprod?`${ux('fastboot','update mode')}: ${esc(fbprod)}`:ux('fastboot','update mode');return `<span class="cbadge fb" title="watch is in the bootloader (fastboot) — flash/backup only, no ADB or watch functions">${l}</span>`;}
  if(adb)return `<span class="dim">${esc(adb)}</span>`;
  return '<span class="dim">&mdash;</span>';
}
// A port whose MAPPED unit is not the one plugged into it. The name stays
// the mapped one deliberately -- renaming a port because something else was
// docked would be worse than saying the two disagree -- but saying nothing
// at all makes the row read as stale, which is exactly how it was reported:
// "the row is not updating, the former device is still shown". The status
// document has carried serial_mismatch since the Pro1-X landed on a port
// mapped to another unit; nothing rendered it.
function mkmismatch(p){
  if(!p.serial_mismatch)return '';
  return ` <span class="cbadge warn" title="${ux(
    'this port is MAPPED to '+esc(p.serial||'?')+' but '+esc(p.dev_serial||'?')+
    ' is plugged into it. The name above is the mapping; readings come from the '+
    'device that is actually here. Onboard the port to rebind it.',
    'a different device is in this slot than the one it is set up for')}">other unit</span>`;
}
function mkadbrow(p){
  // Highest-priority warning: the watch is almost certainly awake and
  // draining right now, and nothing else on the row can show it. Cutting VBUS
  // does not stop a watch in the bootloader — it keeps running on battery,
  // invisible, until flat. That is how sturgeon reached 0%.
  if(p.fb_draining)
    return shelveWrap(p,'<span class="err">draining in fastboot?</span>',
      'last seen in FASTBOOT, port now unpowered — a watch in the bootloader does NOT stop when power is cut, it keeps running on battery until flat and is invisible while it does. Power the port back on, then either boot it or power it off from the on-screen fastboot menu.');
  // A running standby drain test: the watch is deliberately off the bus (port
  // cut, on battery), so without this the row falls through to a bare dash /
  // "no link". Name it AND the feature combo under test, so the connection
  // column reads the run at a glance (drainCfg: idle = baseline, all off).
  // A wanze measurement run: the watch must be left alone or the run is void.
  // Stated in the connection column like the drain test, because that is where
  // the eye goes when deciding whether a watch is free to use.
  if(p.wanze_probing){
    const dr=(p.drain&&p.drain.active)?` · drain test running${drainCfg(p.drain.features)?' — consumers: '+drainCfg(p.drain.features):''}`:'';
    return `<span class="cbadge wanze" title="wanze measurement run in progress since ${fmtAge(p.wanze_probing.since)} ago${dr} — leave this watch alone; using it for anything else voids the run">wanze probing</span>`;
  }
  if(p.drain&&p.drain.active){
    const feat=drainCfg(p.drain.features);
    return `<span class="cbadge drain" title="standby drain test running${feat?' — consumers: '+feat:''}; port cut, watch on battery">drain test${feat?' '+esc(feat):''}</span>`;
  }
  // A port a-d-b parked OFF that is live again: a hub re-enumeration restored
  // its VBUS (volatile PPPS) without a-d-b asking. Beats the state messages
  // below — it is the reason any of them would be wrong — and shows alongside
  // the real connection when the watch has booted back onto adb.
  if(p.repowered){
    const back=p.adb!==null?' '+mkadb(p.adb,null,p.os,p.serial,p.ssh_ip,p.codename,p.ncm)+ncmBadge(p):'';
    return '<span class="cbadge life repowered" title="re-powered since shelved — this port was deliberately parked off but is live again, so a hub re-enumeration (volatile PPPS) restored its VBUS without a-d-b asking. Power it on properly or re-shelve it to clear.">re-powered</span>'+back;
  }
  // A boot we deliberately triggered: white pulse while it is expected up,
  // then a red-flashing "boot failed?" once the ~40s window lapses. Both beat
  // the generic no-link/not-enumerating messages below — we have positive
  // evidence a boot is under way, so we name it.
  if(p.adb===null&&p.lifecycle==='booting')
    return '<span class="cbadge life booting" title="just powered on / rebooted — waiting for it to come up (~40s)">booting up</span>';
  if(p.adb===null&&p.lifecycle==='reconnecting')
    return '<span class="cbadge life booting" title="port power was cut and restored on a running watch — it kept running on battery and is re-enumerating on the bus (not a reboot)">reconnecting</span>';
  if(p.adb===null&&p.lifecycle==='bootfail')
    return '<span class="cbadge life bootfail" title="triggered a boot but it has not come up in time — it may have failed to boot, or is simply not enumerating (flat battery, contact/cable)">boot failed?</span>';
  if(p.adb===null&&p.not_enumerating)
    return '<span class="err" title="a watch is mapped to this powered port but never enumerated — flat-battery bootloop, bad contact, or the watch was removed. Tip: holding the watch in fastboot draws less than booting and lets a flat battery charge past the boot threshold.">not enumerating</span>';
  if(p.adb===null&&p.power===true&&p.connected===false)
    return '<span class="warn" title="port is powered but nothing is electrically connected — no watch docked, or a dead cable/contact. No claim which: the plug being pulled and a bad contact look identical from here.">no link</span>';
  // A safely-down or worn watch is offline on purpose — say so here rather than
  // a bare dash, so the connection column reads as intentional, not a fault.
  if(p.adb===null&&p.lifecycle==='down')
    return '<span class="cbadge life down" title="shelved — gracefully powered down, port off, not draining (a deliberate, safe off)">shelved</span>';
  if(p.adb===null&&p.lifecycle==='worn')
    return '<span class="cbadge life worn" title="worn — off the rig via the wear toggle; port held for re-docking">worn</span>';
  // The unpowered no-claim case: a-d-b has nothing to read and says so with a
  // dash. That dash is honest but useless when mo KNOWS the watch is off, so
  // it is the second place the manual correction is offered.
  if(p.can_shelve&&p.adb===null)
    return shelveWrap(p,'<span class="dim">&mdash;</span>',
      'port is off and nothing is reachable, so a-d-b makes no claim about this watch — it cannot tell a safely halted watch from one running flat on battery. Click to record what you know.');
  return mkadb(p.adb,null,p.os,p.serial,p.ssh_ip,p.codename,p.ncm)+ncmBadge(p);
}
// The manual state correction. a-d-b can only vouch for an off-state it
// delivered itself; however else a watch ended up powered down — the fastboot
// menu, a held button, a pulled cradle — the host never saw it, and no amount
// of polling resolves that. So the ambiguous badge becomes the way in, per the
// rule that an action belongs to the indicator that changes when it succeeds:
// this one turns the badge into "shelved".
function shelveWrap(p,inner,tip){
  if(!p.can_shelve)return `<span title="${tip}">${inner}</span>`;
  // A bare wrapper, NOT a .cbadge: the badge inside already carries the colour
  // that encodes the consequence (red for the draining warning, dim for the
  // no-claim dash) and re-skinning it here would flatten that.
  return `<button class="shelvable" title="${tip}&#10;&#10;a-d-b cannot verify this — click to correct the state by hand" `+
    `onclick="menuShelve(event,'${jsq(p.slot_loc+':'+p.port)}','${jsq(p.codename||'')}')">${inner}</button>`;
}
function menuShelve(ev,slot,codename){
  ev.stopPropagation();
  openMenu(ev,menuIdent(codename,slot,'watch')+
    `<div class="menu-hd">correct the state a-d-b could not observe</div>`+
    grpBox(mi('po','Actually powered down &mdash; mark shelved',`shelveGo('${jsq(slot)}')`))+
    `<div class="menu-hd heldnote">recorded on your word, not measured. It clears itself: powering the port on, or simply seeing the watch live again, drops the claim.</div>`);
}
function clearSeat(slot,codename){
  fetch('/api/clear-port/'+_api(slot),{method:'POST'}).then(r=>r.json()).then(d=>{
    if(d.ok)toast(d.noop?'this seat was already empty':'cleared '+(d.cleared||codename||'the watch')+' from this seat \u2014 the next watch here is onboarded fresh');
    else toastErr('could not clear the seat: '+(d.error||'unknown'));
    refresh();
  }).catch(()=>toastErr('could not reach the rig to clear the seat'));
}
function shelveGo(slot){
  fetch('/api/declare-shelved/'+_api(slot),{method:'POST'}).then(r=>r.json()).then(d=>{
    if(d.ok)toast('recorded as shelved — safely powered down');
    else toastErr('could not record: '+(d.error||'unknown'));
    refresh();
  }).catch(()=>toastErr('could not record the state'));
}
// Keyed row reconcile: replacing the whole tbody innerHTML every refresh
// destroyed and recreated every product <img>, so each thumbnail reloaded and
// blanked briefly — a visible flicker and wasted decode of the full-size
// images. Instead, key each row (by its slot, or a hub header by location) and
// only rebuild rows whose HTML actually changed; unchanged rows keep their
// exact DOM node — moved, not recreated — so their images never reload.
const _rowSig={};
function _rowKey(html){
  const m=html.match(/id="wr-([^"]+)"/);
  if(m)return 'row:'+m[1];
  // Key hub headers by their ADDRESS, never by the label. Auto-naming gives
  // every chip in one physical box the same name, so keying on the label
  // collapsed all five "Sabrent" headers onto one key — and a repeated key is
  // dropped here, so four of them silently never reached the DOM.
  const hid=html.match(/id="hub-([^"]+)"/);
  if(hid)return 'hub:'+hid[1];
  const h=html.match(/class="hl">([^<]*)</);
  if(h)return 'sec:'+h[1];
  return 'x:'+html.length;
}
function reconcileRows(tb, htmls){
  // NEVER rebuild rows out from under a text field being typed in. The
  // Control Center already carries this guard for the weather city input; the
  // row table never got it, and the Orbit "add by IP/hostname" box lost focus
  // and its text every 3s poll, after two or three characters (mo).
  //
  // Reusing the node is not enough to protect it: replaceChildren below
  // detaches and re-inserts EVERY node, including the ones whose html was
  // unchanged, and detaching a focused element blurs it. The header's html
  // being constant -- which it is -- does not save the field inside it.
  const a=document.activeElement;
  if(a&&a.tagName==='INPUT'&&tb.contains&&tb.contains(a))return;
  // A watch entry is TWO rows: the visible <tr class="wr"> and its hidden
  // <tr class="lr"> log row that carries id="log-<slot>". They arrive as one
  // concatenated html string and must both reach the DOM — taking only
  // firstElementChild dropped every log row, so the flash/onboard streams had
  // no box to write to and doFl/doRemap bailed at once. Keep each key's whole
  // group of nodes together.
  const existing={};
  for(const el of Array.from(tb.children)){
    const k=el.getAttribute('data-k'); if(k!==null)(existing[k]||(existing[k]=[])).push(el);
  }
  const seen=new Set(), out=[];
  for(const html of htmls){
    const key=_rowKey(html);
    if(seen.has(key))continue;
    seen.add(key);
    let group=existing[key];
    if(!(group && _rowSig[key]===html)){          // new or changed → build fresh
      const tmp=document.createElement('tbody');
      tmp.innerHTML=html;
      group=Array.from(tmp.children);
      group.forEach(el=>el.setAttribute('data-k',key));
      _rowSig[key]=html;
    }
    for(const el of group)out.push(el);            // unchanged → reuse the nodes
  }
  for(const k in _rowSig)if(!seen.has(k))delete _rowSig[k];
  tb.replaceChildren(...out);
}
function drainCfg(f){
  // The standby consumers a drain run captured at start — for per-feature
  // attribution ("this run had WiFi on, that one didn't"). "idle" = all off.
  if(!f)return '';
  const on=[]; if(f.wifi)on.push('wifi'); if(f.bt)on.push('BT'); if(f.aod)on.push('AoD');
  return on.length?on.join('·'):'idle';
}
function orbitBadge(p){
  // The connection column for an orbit row: a WiFi pill with the IP (the wire it
  // rides), physical-first grammar shared with adb/ssh. Offline → an honest note
  // with the last-live age. A BT pill (+serial) will join this when BT lands.
  if(p.reachable){
    // The pill carries the SERIAL, not the address. The address is already on
    // this row, beside the name, so repeating it here said one thing twice and
    // left the identity — the only thing that matches an Orbit row to a rig
    // row — shown nowhere. Prefer the serial the PORT row displays when the
    // two are linked: a watch answers different serials on different channels,
    // and matching is the whole point of showing one.
    const id=p.docked_serial||p.serial||'';
    return `<button class="cbadge wifi" onclick="openNC('${jsq(p.serial||'')}','${jsq(p.codename||'')}',event,'${jsq(p.ip||'')}','orbit')" `+
      `title="reachable over WiFi at ${esc(p.ip||'')}${p.docked_serial&&p.docked_serial!==p.serial?` — answers ${esc(p.serial)} over the air`:''} — click for network details">`+
      `WiFi <span class="dim">${esc(id)}</span></button>`;
  }
  const age=fmtAge(p.last_live_ts);
  return `<span class="dim" title="off WiFi — last live ${age||'unknown'} ago">offline${age?' &middot; '+age:''}</span>`;
}
// A node that is fed work intermittently flips between 0 and 1 jobs from one
// poll to the next. Measured on the live cluster: 45 samples, one per second,
// the w541 alternating 0/1 the whole time while the cluster never once went
// idle. Rendering each sample literally makes a working node strobe, which
// reads as a fault and hides the state that actually matters.
//
// So remember when each node last held a job and keep calling it busy for a
// short grace. This is smoothing, not lying: the slot count beside it is always
// the current sample, and a node that genuinely stops goes idle within seconds.
const MROOM_BUSY_GRACE_MS=12000;
let mroomLastBusy={};
function mroomBusy(n,now){
  if(n.jobs_used>0){mroomLastBusy[n.host]=now;return true;}
  const t=mroomLastBusy[n.host];
  return !!t && (now-t)<MROOM_BUSY_GRACE_MS;
}
function mroomState(n,reachable,recentlyBusy){
  // Three states that must never collapse into two: a node doing work, a node
  // deliberately idle, and a node we cannot see. Only the third is a problem.
  if(!reachable) return {cls:'deadrow', badge:`<span class="cbadge err" title="the scheduler did not answer — builds are running LOCAL right now, not distributed">unreachable</span>`};
  if(n.jobs_used>0) return {cls:'', badge:`<span class="cbadge ch" title="compiling ${n.jobs_used} of ${n.jobs_max} slots">building ${n.jobs_used}</span>`};
  if(recentlyBusy) return {cls:'', badge:`<span class="cbadge ch" title="fed work intermittently — held as working for a few seconds so an active node does not strobe between polls">building</span>`};
  return {cls:'idlerow', badge:`<span class="dim" title="registered and healthy, no jobs assigned">idle</span>`};
}
function mroomTemp(n){
  // Optional throughout: a node we cannot SSH into simply shows no temperature.
  if(typeof n.temp_c!=='number') return '';
  // Laptops run hot under sustained compile load and that is not news. Only
  // the thermal limit is worth colouring, because that is where the node
  // starts throttling and the cluster quietly loses the capacity it advertises.
  const c=n.temp_c;
  const cls=c>=100?'hot':(c>=98?'warm':'');
  const why=c>=100?'at the thermal limit — this node is very likely throttling'
        :(c>=98?'close to the thermal limit':'normal for a laptop under compile load');
  return `<span class="mtemp ${cls}" title="${esc(n.temp_sensor||'cpu')}: ${why}">${c.toFixed(0)}\u00b0C</span>`;
}
function renderMachineRoom(mr,rows){
  // Hidden ENTIRELY when this host is not part of a cluster: no empty frame,
  // no error strip. Most machines running a-d-b have never heard of icecream.
  if(!mr||!mr.nodes||!mr.nodes.length) return;
  const live=!!mr.reachable;
  const now=Date.now();
  const bits=[];
  if(mr.netname) bits.push('net '+esc(mr.netname));
  bits.push(mr.jobs_used+'/'+mr.slots+' slots busy');
  if(mr.uptime_s) bits.push('scheduler up '+fmtAge(Date.now()/1000-mr.uptime_s));
  if(!live) bits.push('scheduler unreachable');
  else if(mr.building) bits.push('DISTRIBUTING');
  rows.push(
    `<tr class="hub-hdr mroom-hdr"><td colspan="8">`+
    `<span class="hl">&#x2699; Machine Room</span>`+
    `<span class="dim">${esc(bits.join(' \u00b7 '))}</span>`+
    `</td></tr>`);
  mr.nodes.forEach(n=>{
    const st=mroomState(n,live,mroomBusy(n,now));
    // Clamp the BAR, never the number: a node can be handed more jobs than it
    // advertises, and an unclamped width would make 15/14 and 8/8 look
    // identical once the overflow is clipped. The raw count still tells the
    // truth beside it.
    const raw=n.jobs_max?Math.round(100*n.jobs_used/n.jobs_max):0;
    const pct=Math.min(100,raw);
    const over=n.jobs_used>n.jobs_max;
    const cls=!live?'idle':(n.jobs_used>0?(over?'hot over':(raw>80?'hot':'')):'idle');
    // speed is 0.00 until a node has completed real jobs, so a fresh cluster
    // shows zeros everywhere. Say "not rated yet" rather than imply a fault.
    const spd=n.speed>0?('speed '+n.speed.toFixed(2)):'not rated yet';
    rows.push(
      `<tr class="wr mroom-row ${st.cls}" id="wr-mroom-${esc(n.host)}">`+
      `<td class="pcell"><span class="orbitglyph" title="compile node on the asteroid">&#x2699;</span></td>`+
      `<td class="smtc"></td>`+
      `<td class="connc">${st.badge}</td>`+
      `<td class="thumb"></td>`+
      `<td><b class="cn">${esc(n.host)}</b> <span class="dim mroom-host">${esc(n.ip)}</span></td>`+
      `<td class="stats"><span class="dim">${esc(n.arch)} &middot; ${esc(spd)} &middot; load ${n.load}/1000</span>${mroomTemp(n)}</td>`+
      `<td class="batc" title="${n.jobs_used} of ${n.jobs_max} compile slots in use${over?' \u2014 over-subscribed: the scheduler is pushing more jobs than this node advertises, which is normal under load':''}">`+
        `<span class="slots ${cls}"><i style="width:${pct}%"></i></span> `+
        `<span class="dim">${n.jobs_used}/${n.jobs_max}</span></td>`+
      `<td class="actc"></td>`+
      `</tr>`);
  });
}
function renderDirect(hub,rows,lo,hi){
  // A watch on a USB port that belongs to no mapped hub: on the wire like a
  // hub row, portless like an orbit row. No power cells, because a socket that
  // cannot switch its own VBUS has nothing to put in them -- the Smart column
  // states that once, which is the whole truth about this port.
  rows.push(
    `<tr class="hub-hdr direct-hdr"><td colspan="8">`+
    `<span class="hl">&#x1F50C; Direct USB</span>`+
    `<span class="dim">${esc(hub.description)}</span></td></tr>`
  );
  hub.ports.forEach(p=>{
    const nm=p.named?watchName(p.machine):p.serial;
    const act=p.named
      ? `<span class="dim" title="${ux('known by serial, not by port','a-d-b recognises this watch')}">named</span>`
      : `<button class="btn" onclick="identifyDirect('${jsq(p.serial)}')" title="ask the watch its codename and remember it, so it is recognised every time it is plugged in">name it</button>`;
    rows.push(
      `<tr class="wr direct-row" id="wr-direct-${esc(p.serial)}">`+
      `<td class="pcell"><span class="dirglyph" title="plugged straight in - on no mapped hub port">&#x1F50C;</span></td>`+
      `<td class="smtc">${p.unpowered
        ? `<span class="cbadge err" title="${ux('the watch reports no external power (power_supply online=0) while still enumerated — its port delivers data but no VBUS, which is what a hub&#39;s physical per-port button does: no register can see it','this watch is getting NO power - it is running down its own battery, even though it is still connected')}">${ux('NO VBUS','no power')}</span>`
        : `<span class="cbadge no" title="${ux('bare port: no per-port power switching','this socket is always powered - it cannot be switched off')}">${ux('NO!','always on')}</span>`}</td>`+
      `<td class="connc">${mkadb(p.adb,null,p.os,p.serial,p.ssh_ip,nm,p.ncm)}</td>`+
      `<td class="thumb">${mkthumb(p)}</td>`+
      `<td><b class="cn" onclick="openCC('${jsq(p.serial)}','${jsq(p.machine||p.serial)}',event)" title="${ux('open Control Center','click for details')}">${esc(nm)}</b></td>`+
      `<td class="stats"></td>`+
      `<td class="batc" id="bat-direct-${esc(p.serial)}">${mkbatCell(p,lo,hi)}</td>`+
      `<td class="actc">${act}</td>`+
      `</tr>`
    );
  });
}
function identifyDirect(serial){
  fetch('/api/onboard/identify/'+encodeURIComponent(serial),{method:'POST'})
    .then(r=>r.json()).then(d=>{
      toastRes(d&&d.ok,'named '+((d&&d.codename)||''),(d&&d.error)||'could not name the watch');
      if(d&&d.ok)refresh();
    }).catch(()=>toastErr('could not name the watch'));
}
function renderOrbit(hub,rows,lo,hi){
  // The Orbit section: a virtual hub of watches reached over the air. Same row
  // grammar as a physical hub minus power/port/smart, so it reads as one fleet.
  // The header carries a Launch-by-IP box; its row HTML is constant, so
  // reconcileRows reuses the node and never wipes what is being typed.
  rows.push(
    `<tr class="hub-hdr orbit-hdr"><td colspan="8">`+
    `<span class="hl">&#x1F6F0; Orbit</span><span class="dim">${esc(hub.description)}</span>`+
    `<span class="orbit-add"><input id="orbip" type="text" placeholder="Add watch to orbit by IP/hostname" `+
      `spellcheck="false" autocomplete="off" onkeydown="if(event.key==='Enter')launchOrbit()">`+
    `<button class="btn ex" onclick="launchOrbit()" title="SSH-probe this address and launch the watch into orbit">Launch</button></span>`+
    `</td></tr>`
  );
  if(!hub.ports.length){
    rows.push(`<tr class="wr" id="wr-orbit-none"><td colspan="8" class="dim">Nothing in orbit yet — launch a watch by its WiFi IP above.</td></tr>`);
    return;
  }
  hub.ports.forEach(p=>{
    rows.push(
      `<tr class="wr orbit-row${p.reachable?'':' offrow'}" id="wr-orbit-${esc(p.serial)}">`+
      `<td class="pcell"><span class="orbitglyph" title="in orbit — reached over the air, not on a USB port">&#x1F6F0;</span></td>`+
            // The port column is empty on an orbit row, so the space says the one
      // thing this section cannot otherwise show: whether the watch is ALSO on
      // the rig. Docked is neutral -- it is here, nothing follows from it.
      // Orbiting is the state with consequences: no power control, no
      // flashing, and it can walk out of range.
      `<td class="smtc">${p.docked
        ? `<span class="cbadge bat" title="${ux('also on a rig port right now — this row is the WiFi link to the same watch','this watch is on the dock as well; this row is its WiFi connection')}">${ux('docked','on the dock')}</span>`
        : `<span class="cbadge orbiting" title="${ux('not on any rig port — reachable over WiFi only. Power, charging and flashing need it back in a cradle.','away from the dock, reachable over WiFi only')}">${ux('orbiting','away')}</span>`}</td>`+
      `<td class="connc">${orbitBadge(p)}</td>`+
      `<td class="thumb">${mkthumb(p)}</td>`+
      `<td><b class="cn${p.reachable?'':' offname'}" onclick="openCC('${jsq(p.serial)}','${jsq(p.codename)}',event)" title="${isDev()?'open Control Center over WiFi (stale if offline)':'codename '+esc(p.codename)+' — click for details'}">${esc(watchName(p.codename))}</b> <span class="dim orbit-ip">${esc(p.ip||'')}</span></td>`+
      `<td class="stats"></td>`+
      `<td class="batc" id="bat-orbit-${esc(p.serial)}">${mkbatCell(p,lo,hi)}</td>`+
      `<td class="actc">${p.landed
        ? `<button class="btn ex" onclick="relaunch('${jsq(p.serial)}','${jsq(p.codename)}')" title="${ux('look for this watch at its last known address again. Nothing here can switch its WiFi back on — that has to happen on the watch — so this asks whether it has.','check whether this watch is back on WiFi')}">Launch</button>`
        : `<button class="btn ex" onclick="armGo(this,&quot;doLand('${jsq(p.serial)}','${jsq(p.codename)}')&quot;,'land ${jsq(p.codename||'')}')" title="${ux('land this watch: switch its WiFi and Bluetooth off from here. A watch on the rig stays reachable over USB; one that is NOT on the rig becomes unreachable until it is docked again, and its row stays as the way back.','switch this watch off the air. If it is not on the dock, nothing can reach it until you dock it again.')}">land</button>`}</td>`+
      `</tr>`
    );
  });
}
function launchOrbit(){
  const el=document.getElementById('orbip');if(!el)return;
  const ip=(el.value||'').trim();if(!ip){el.focus();return;}
  el.disabled=true;
  fetch('/api/orbit/launch/'+encodeURIComponent(ip),{method:'POST'})
    .then(r=>r.json()).then(d=>{
      el.disabled=false;
      if(d&&d.ok){toast('launched '+(d.member.codename||d.member.serial)+' into orbit');el.value='';refresh();}
      else{toastErr((d&&d.error)||'launch failed — is the watch on WiFi in SSH mode?');el.focus();}
    }).catch(()=>{el.disabled=false;toastErr('launch failed');el.focus();});
}
// Armed through armGo, like every other destructive action: the first click
// relabels the button with what the second one will do. No confirm() dialog --
// for a watch NOT on the rig this is one-way, its radios go off over the very
// link being used, and nothing can reach it until it is docked again.
function doLand(serial,name){
  fetch('/api/orbit/deorbit/'+encodeURIComponent(serial),{method:'POST'})
    .then(r=>r.json()).then(d=>{
      toastRes(d&&d.ok,name+' landed'+((d&&d.switched&&d.switched.length)?' ('+d.switched.join(', ')+' off)':''),
               (d&&d.error)||'landing failed');
      refresh();
    }).catch(()=>toastErr('landing failed'));
}
function relaunch(serial,name){
  toast('looking for '+name+' at its last known address…');
  fetch('/api/orbit/rescan/'+encodeURIComponent(serial),{method:'POST'})
    .then(r=>r.json()).then(d=>{
      toastRes(d&&d.ok,name+' is back on the air',
               (d&&d.error)||'no answer — still landed');
      refresh();
    }).catch(()=>toastErr('could not look for '+name));
}
function render(data){
  lastData=data;
  const tb=document.getElementById('tb');
  const hubs=(data&&data.hubs)||[];
  // Catch a forgotten screen-force-on (mcetool -D on) anywhere in the fleet:
  // it drains the watch invisibly, so surface it loudly with a release-all.
  const forced=[];hubs.forEach(h=>h.ports.forEach(p=>{if(p.screen_forced)forced.push(p.codename||p.serial)}));
  const al=document.getElementById('alert');
  al.innerHTML=forced.length?`screen forced ON, draining: <b>${forced.map(esc).join(', ')}</b> `+
    `<a href="#" onclick="releaseAllScreens();return false">release all</a>`:'';
  const lo=(data&&data.thresholds&&data.thresholds.low)||40;
  const hi=(data&&data.thresholds&&data.thresholds.high)||80;
  const floor=(data&&data.drain_floor)||15;
  const wearH=(data&&data.wearable_min_hours)||24;
  usbPref=(data&&data.usb_mode_preference)==='ssh'?'ssh':'adb';
  const upl=document.getElementById('usbpreflink');
  if(upl)upl.textContent=usbPref==='ssh'?'prefer SSH':'prefer ADB';
  // Nothing mapped -> the guide opens itself, every page load, until something
  // is. There is no button to summon it: a user who has just installed a-d-b
  // does not know it exists, and a rig whose mapping was lost needs it back
  // without anyone remembering where it lives.
  if(data&&data.fresh&&!_gDismissed&&!gGuideOpen())openGuide();
  if(!hubs.length){tb.innerHTML='<tr><td colspan="8" class="dim">No watches configured yet.</td></tr>';return}
  const rows=[];
  const present=new Set();   // serials enumerated this render, for the plug flash
  hubs.forEach(hub=>{
    if(hub.hidden&&!showHidden)return;
    if(hub.location==='orbit'){renderOrbit(hub,rows,lo,hi);return;}
    if(hub.location==='direct'){renderDirect(hub,rows,lo,hi);return;}
    const hubHideBtn=`<a href="#" class="hidebtn" onclick="doHideHub('${jsq(hub.location)}');return false" title="${hub.hidden?'un-hide this hub':'hide/show this hub'}">${hub.hidden?'&#x2295;':'&#x2296;'}</a>`;
    // Lead with the physical-box name (A16 #1, the dock, …) so a row's box is
    // obvious; the raw chip address follows, dimmed. The pencil renames the box.
    const hubHl=hub.name?esc(hub.name):esc(hub.location);
    const hubAddr=hub.name?`<span class="dim">${esc(hub.location)}</span>`:'';
    const hubRenameBtn=`<a href="#" class="hidebtn" onclick="doRenameHub('${jsq(hub.name_prefix||hub.location)}','${jsq(hub.name||'')}');return false" title="rename this hub">&#x270e;</a>`;
    rows.push(`<tr class="hub-hdr${hub.hidden?' hiddenrow':''}" id="hub-${hub.location}"><td colspan="8"><span class="hl">${hubHl}</span>${hubAddr}<span class="dim">${esc(hub.description)}</span> ${hubRenameBtn} ${hubHideBtn}</td></tr>`);
    const visPorts=hub.ports.filter(p=>showHidden||!p.excluded);
    visPorts.forEach((p,i)=>{
      if(p.empty){
        const slot=p.slot_loc+':'+p.port;
        const busy=!!(srcs[slot]||p.flashing);
        const d=(busy||p.excluded)?' disabled':'';
        const fbLabel=p.fastboot_product?`fastboot: ${esc(p.fastboot_product)}`:(p.adb==='fastboot'?'fastboot':'');
        const nameCell=p.unmapped
          ?`<span class="dim">${esc(p.codename)} <span style="font-size:.8em;opacity:.6">(click Onboard)</span></span>`
          :(p.fastboot_product?`<span class="warn">${esc(p.fastboot_product)}</span>`:(devLabel(p)||'<span class="dim">&mdash;</span>'));
        const onb=onboardStart[slot];
        // Onboarding blinks white in the connection column, exactly like booting/
        // reconnecting, so a port being brought up reads the same everywhere.
        let adbCell=onb?'<span class="cbadge life booting" title="onboarding — powering on, booting and identifying the watch">onboarding</span>'
          :(p.adb==='fastboot'?`<span class="warn">${fbLabel}</span>`:mkadbrow(p));
        // A device is on the port but neither adb nor fastboot claims it: say
        // what sysfs sees rather than leaving the column blank.
        if(!onb&&!p.adb&&p.dev_link)
          adbCell=p.dev_unconfigured
            ?'<span class="cbadge warn" title="enumerated but unconfigured — see the name column">unconfigured</span>'
            // A device can offer a network link INSTEAD of adb and still have
            // told us exactly what it is -- that is how every SailfishOS phone
            // arrives. This branch used to overwrite the connection cell with
            // the raw link type whatever we knew, so the badge was built and
            // then thrown away: a Jolla phone showed the word "rndis" and
            // could never show its own mark, however completely it had been
            // identified (moWerk, who watched it do that for an afternoon).
            : (p.os&&p.ssh_ip)
              ?mkadb('ssh','',p.os,p.dev_serial,p.ssh_ip,p.codename||p.dev_serial||'',false)
              :`<span class="cbadge" title="seen in sysfs only — the adb server does not list it">${esc(p.dev_link)}</span>`;
        const pwrCls=p.power===true?'tgl tgl-on':'tgl tgl-off';
        const pwrLbl=p.power===true?'<span class="dot don"></span>ON':'<span class="dot doff"></span>OFF';
        const pwrFn=`pwrMenu(event,'${slot}',${p.power===true},${p.smart===false},'${jsq(p.codename||'')}',false)`;
        // Onboard is a fill pill: idle it's a green action button; while onboarding
        // it fills left→right over the expected duration (the timed fill primitive).
        // While onboarding the pill is CLICKABLE (click again to stop — it never
        // gives up on its own). For the first ONBOARD_SECS it fills left→right;
        // after that it keeps looking (slow boot / pre-charge) and pulses.
        let onboardBtn;
        if(p.excluded){onboardBtn='';}
        else if(onb){
          const el=(Date.now()-onb.t0)/1000;
          onboardBtn=(el<onb.dur)
            ?fillPill('busy',{dur:onb.dur,el:el},'onboarding&hellip;',{click:`doRemap('${slot}')`,title:'onboarding — click to stop'})
            :fillPill('busy pulsing',100,'still looking&hellip;',{click:`doRemap('${slot}')`,title:'still looking (slow boot / pre-charge) — click to stop'});
        }else{
          onboardBtn=fillPill('ob',0,'Onboard',{click:`doRemap('${slot}')`,title:'power on, boot, then identify and map this watch'});
        }
        rows.push(
          `<tr class="wr empty${p.excluded?' excl':''}" id="wr-${slot}">` +
          `<td class="pcell"><button class="${pwrCls}"${d} title="${p.power===true?'power the port off':'power the port on'}" onclick="${pwrFn}">${pwrLbl}</button>${mkport(p,slot)}</td>` +
          `<td class="smtc">${mksmart(p,slot,d)}</td>` +
          `<td class="connc">${adbCell}</td>` +
          `<td class="thumb">${mkthumb(p)}</td>` +
          `<td>${nameCell}</td>` +
          `<td class="stats">${mkstrip(p,wearH)}</td>` +
          `<td class="dim batc">&mdash;</td>` +
          `<td class="actc">`+onboardBtn+fbMenuBtn(p,slot)+mkhide(slot,p.excluded)+`</td>` +
          `</tr>` +
          `<tr class="lr" id="lr-${slot}"><td colspan="8"><div class="log${busy?' show':''}" id="log-${slot}"></div></td></tr>`
        );
      }else{
        const slot=p.slot_loc+':'+p.port;
        // A watch that just enumerated (absent last render) flashes its row.
        const enumd=p.serial&&p.adb==='device';
        if(enumd)present.add(p.serial);
        const isNew=enumd&&!firstStatus&&!seenSerials.has(p.serial);
        // Only a FUTURE end time is a countdown: accepting a stale/past one
        // creates a tick->expire->refresh->re-add loop that hammers the API.
        if(p.charge_end_ts&&p.charge_end_ts*1000>Date.now()&&!chargeEnd[slot])chargeEnd[slot]=p.charge_end_ts*1000;
        if(!p.charging_active&&chargeEnd[slot])delete chargeEnd[slot];
        const charging=!!p.charging_active;
        const draining=!!(p.drain&&p.drain.active);
        const wb=!!(p.workbench&&p.workbench.active);
        const isFb=p.adb==='fastboot';
        const logActive=!!(srcs[slot]||p.flashing);
        const busy=!!(logActive||charging||draining||wb);
        const noSw=p.smart===false;
        const dp=(busy||noSw||p.excluded)?' disabled':'';
        // Keep the PORT POWER toggle live even on a 'not smart' port: that verdict
        // is often a transient false negative (a slow or momentarily-busy switch),
        // and a dimmed/disabled toggle reads as a powered-off port. Let the user
        // retry; only a genuinely busy or excluded port disables it.
        const dpwr=(busy||p.excluded)?' disabled':'';
        const adb=mkadbrow(p);
        let bat;
        if(wb){
          const w=p.workbench;
          const pct=w.pct!=null?w.pct+'% ':'';
          // Name the holder: on a rig several sessions share, "workbench
          // active" does not tell you whether to wait or take over.
          const who=w.owner?` — held by ${esc(w.owner)}`:'';
          bat=batPill(p,'warn',`${pct}<span class="dim">${esc(w.phase||'')}${w.owner?' ᴋ':''}</span>`,
                      `workbench: battery held in the ${lo}–${hi}% band while you work over WiFi/SSH${w.blind?' (battery unreadable — blind duty cycle)':''}${who}`);
        }else if(charging){
          if(p.charge_losing){bat=batPill(p,'low',`${p.charge_pct!=null?p.charge_pct:'?'}% <span class="dim">&#8595; losing</span>`,'battery is DROPPING while charging — losing power despite the charge attempt. Check contacts / cable / port (the dirty-contact failure).');}
          else if(p.charge_target!=null){bat=batPill(p,'warn',`${p.charge_pct!=null?p.charge_pct:'?'}% <span class="dim">&rarr; ${p.charge_target}%</span>`,'charging');}
          else if(chargeEnd[slot]){const rem=Math.max(0,Math.round((chargeEnd[slot]-Date.now())/1000));const m=Math.floor(rem/60),s=rem%60;bat=batPill(p,'warn',`<span class="dim ctdn">${m}m${String(s).padStart(2,'0')}s</span>`,'charging');}
          else{bat=batPill(p,'warn','<span class="dim">starting&hellip;</span>','charging');}
        }
        else if(draining){
          const dr=p.drain;
          let txt=(dr.last_pct!==null?dr.last_pct+'%':'?%')+' <span class="dim">&#x2193;</span>';
          if(dr.drain_rate!==null&&dr.drain_rate>0){
            txt=`${dr.last_pct}% <span class="dim">&minus;${dr.drain_rate.toFixed(1)}%/h`;
            if(dr.last_pct>floor){const estH=(dr.last_pct-floor)/dr.drain_rate;txt+=` (~${fmtDur(estH)})`;}
            txt+='</span>';
          }
          const cfg=drainCfg(dr.features);   // the WiFi/BT/AoD config this run captured
          if(cfg)txt+=` <span class="drain-cfg" title="consumers on for this run (per-feature drain attribution)">${cfg}</span>`;
          bat=batPill(p,'warn',txt,'drain test running'+(cfg?' — consumers: '+cfg:''));
        }else if(p.drain&&p.drain.done&&p.drain.last_pct!==null){
          const dr=p.drain;
          const summary=dr.drain_rate!==null?` &minus;${dr.drain_rate.toFixed(1)}%/h`:'';
          bat=batPill(p,batBand(p.battery,lo,hi),`${p.battery!=null?p.battery+'%':'—'}<span class="dim"> (test: ${dr.last_pct}%${summary})</span>`,'battery — click for details');
        }else{
          bat=mkbatCell(p,lo,hi);
        }
        // `live` marks a watch that is UP: cutting its VBUS leaves it running on
        // battery where the host cannot see it, so that item arms first.
        const pwrFn=`pwrMenu(event,'${slot}',${p.power===true},${noSw},'${jsq(p.codename||'')}',${p.adb==='device'||p.adb==='ssh'})`;
        const pwrCls=p.power===true?'tgl tgl-on':'tgl tgl-off';
        const pwrLbl=p.power===true?'<span class="dot don"></span>ON':'<span class="dot doff"></span>OFF';
        const isRef=refreshing.has(slot);
        rows.push(
          `<tr class="wr${isRef?' refreshing':''}${p.excluded?' excl':''}${isNew?' justplugged':''}${p.lifecycle==='worn'?' worn':''}" id="wr-${slot}">` +
          `<td class="pcell"><button class="${pwrCls}"${dpwr} title="${noSw?'marked not-smart — click to try switching anyway':(p.power===true?'power the port off':'power the port on')}" onclick="${pwrFn}">${pwrLbl}</button>${mkport(p,slot)}</td>` +
          `<td class="smtc">${mksmart(p,slot,dp)}</td>` +
          `<td class="connc"${p.serial?` id="conn-${esc(p.serial)}"`:''}>${adb}</td>` +
          `<td class="thumb">${mkthumb(p)}</td>` +
          `<td>`+(p.serial
            ?`<b class="cn${p.adb?'':' offname'}" onclick="openCC('${jsq(p.serial)}','${jsq(p.codename)}',event)" title="${isDev()?'open Control Center (stale if offline)':'codename '+esc(p.codename)+' — click for details'}">${esc(watchName(p.codename))}</b>`
            :`<b class="${p.adb?'':'offname'}" title="${isDev()?'':'codename '+esc(p.codename)}">${esc(watchName(p.codename))}</b>`)+mklife(p)+mkheld(p)+mkmismatch(p)+(p.screen_forced?`<span class="scrn" onclick="releaseScreen('${jsq(p.serial)}')" title="screen forced ON (draining) — click to release">screen</span>`:'')+`</td>` +
          `<td class="stats">${mkstrip(p,wearH)}</td>` +
          `<td class="batc" id="bat-${slot}">${bat}</td>` +
          `<td class="actc" id="act-${slot}">` +
          `<button class="btn ex${isRef?' pulsing':''}"${p.excluded?' disabled':''} onclick="menuExecute(event,'${slot}',${isFb},${charging},${draining},${p.power===true},${noSw},'${jsq(p.serial||'')}',${wb},'${jsq(p.adb||'')}','${jsq(p.ssh_ip||'')}',${p.wear?1:0},'${jsq(p.codename||'')}','${jsq((p.held&&p.held.kind)||'')}',${!!(p.wanze_known||p.wanze)})" title="refresh · power/charge/drain · flash/backup · workbench · wear">menu</button>` +
          `</td></tr>` +
          `<tr class="lr" id="lr-${slot}"><td colspan="8"><div class="log${logActive?' show':''}" id="log-${slot}"></div></td></tr>`
        );
      }
    });
  });
  // The Machine Room sits below Orbit: physical hubs, then watches in orbit,
  // then the compute the asteroid itself runs on. Renders nothing at all when
  // this host is not part of a compile cluster.
  // The compile cluster is developer furniture — it says nothing about a watch.
  renderMachineRoom(isDev()&&data&&data.machineroom, rows);
  reconcileRows(tb, rows);
  seenSerials=present; firstStatus=false;
  Object.keys(srcs).forEach(c=>{const b=document.getElementById('log-'+c);if(b)b.classList.add('show');});
  if(Object.keys(chargeEnd).length>0&&!countdownRunning)tickCountdown();
}
// ── Control Center — one tabbed window ──────────────────────────────────────
// System, Network and Battery were three separate overlays in 0.8, but all
// three fetched the SAME /api/watch/<serial> blob and shared one graph store —
// so they fold into a single window whose tabs swap the body. One serial, one
// cache, one poll: switching tabs re-renders the cached blob with NO refetch
// and NO graphReset, so every tab's graph keeps filling across a switch.
let ctlSerial=null, ctlName=null, ctlAX=0, ctlAY=0;
let ctlTab='vit', ctlSshIp=null, ctlMode=null;
let ctlRowTop=0, ctlRowH=0;   // the triggering row's geometry (see placeCC)
let ctlMoved=false, ctlPlaced=false, _drag=null;   // manual pos, placed-once, active drag
// The tab bar. Order is System → Network → Battery here; Settings and Live join
// in later steps, landing the final System · Settings · Network · Battery · Live.
const CTL_TABS=[['ident','Identity'],['vit','Vitals'],['net','Connect'],['bat','Power'],['diag','Diag'],['ana','Analysis'],['set','Settings']];
// Last-fetched payload per serial, so re-opening paints instantly from the
// previous values while the fresh fetch is in flight — and a self-cancelling
// poll keeps the open window live (important over SSH, where a fetch is slow).
const ctlCache={};
const ctlSettings={};   // per-serial mirrored settings rows (or an error)
let ctlDate=null;       // the Settings-tab clock spinners' dialled value
let ctlDateTouched=false;   // once the user dials a spinner, stop tracking now
const ctlPending=new Set(); // Settings-tab writes in flight — keys pulse until confirmed
let ctlPoll=null;
// Shared cell/section builders — one definition for every tab body (each used
// to redefine its own identical copy).
const _kv=(k,v)=>`<div class="cc-k">${k}</div><div class="cc-v">${esc(v==null||v===''?'\\u2014':String(v))}</div>`;
const _kvg=(k,v,g)=>`<div class="cc-k">${k}</div><div class="cc-v">${esc(v==null||v===''?'\\u2014':String(v))}${g||''}</div>`;
const _sec=(t,r)=>`<div class="cc-sec"><div class="cc-sech">${t}</div><div class="cc-grid">${r}</div></div>`;
const _num=x=>(x==null||x===''||isNaN(+x))?null:+x;
// adb is a warm channel (poll briskly); SSH pays a handshake per call, so a
// 3s poll would never keep up — pace it to 10s. The panel header shows which.
function panelPollMs(d){return (d&&d.transport==='ssh')?10000:3000;}
function pollTag(d){return d?` <span class="dim" title="live refresh interval">&middot; ${d.transport==='ssh'?'10s &middot; ssh':'3s'}</span>`:'';}

// ── live btop-style graphs ──────────────────────────────────────────────────
// A temporary history that lives only while a panel is open — one shared store
// (only one panel is ever open), reset on every open so each graph starts empty
// and fills from the right. Each poll appends one sample per metric; we keep the
// last GRAPH_N. Bars are filled blocks, height = the value on a FIXED per-metric
// scale, colour green→red toward the metric's "bad" end (high battery is green,
// high load/temp is red). Newest bar sits at the right by the value, rolling left.
const GRAPH_N=20;
let graphData={}, graphPrev={};
function graphReset(){graphData={}; graphPrev={};}
function graphPush(id,v){
  if(v==null||isNaN(v))return;
  (graphData[id]=graphData[id]||[]).push(+v);
  if(graphData[id].length>GRAPH_N)graphData[id].shift();
}
function graphPushRate(id,cumulative){        // for counters (rx/tx bytes) → per-second rate
  const v=+cumulative, now=Date.now();
  const p=graphPrev[id];
  if(p&&now>p.t&&v>=p.v)graphPush(id,(v-p.v)/((now-p.t)/1000));
  graphPrev[id]={v:v,t:now};
}
function spark(id,min,max,bad){
  const a=graphData[id]||[];
  if(!a.length)return '';
  const bw=3,gap=1,H=13,W=GRAPH_N*(bw+gap);
  let bars='';
  for(let i=0;i<a.length;i++){
    let n=(a[i]-min)/(max-min); n=n<0?0:n>1?1:n;
    const h=Math.max(1,Math.round(n*H));
    const red=bad==='low'?1-n:n;            // fraction of the way to "bad"
    const hue=Math.round(120*(1-red));      // 120=green … 0=red, through amber
    const x=(GRAPH_N-a.length+i)*(bw+gap);  // right-aligned; newest at the far right
    bars+=`<rect x="${x}" y="${H-h}" width="${bw}" height="${h}" fill="hsl(${hue},68%,48%)"/>`;
  }
  return `<svg class="spark" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${bars}</svg>`;
}
function _ncpu(d){const m=(d.cores||'').match(/([0-9]+) *$/);return m?(+m[1]+1):1;}
function _memPct(d){const t=+d.memtotal;return t?Math.round((t-(+d.memfree||0))/t*100):null;}
function _load1(d){const x=parseFloat((d.load||'').split(/ +/)[0]);return isNaN(x)?null:x;}
let wimgAX=0, wimgAY=0, _wimgMoved=false;
let _compo=null;   // {boxW, target, aspect} for an open composite, else null
function sizeComposite(){
  // Set the product width so the screen hole shows the screenshot at `target`
  // px (2/3 of native — the screenshot is heavily JPEG-compressed, so full
  // size shows artefacts). Only width is set (height:auto), so the aspect
  // ratio is always kept; the width is bounded by BOTH viewport dimensions so
  // a small/squished window can't stretch or overflow it. Re-run on resize.
  const prod=document.getElementById('prodimg');
  if(!prod||!_compo)return;
  let w=_compo.target/_compo.boxW;
  w=Math.min(w, window.innerWidth*0.9, window.innerHeight*0.82*_compo.aspect);
  prod.style.width=Math.round(w)+'px'; prod.style.height='auto';
  wimgPlace();
}
window.addEventListener('resize',sizeComposite);
function fmtUp(sec){sec=Math.floor(+sec||0);const d=Math.floor(sec/86400),h=Math.floor(sec%86400/3600),m=Math.floor(sec%3600/60);return (d?d+'d ':'')+(h||d?h+'h ':'')+m+'m';}
function placeOverlay(el,ax,ay){
  // Anchor to the click; flip ABOVE the anchor if the panel would run off the
  // bottom (its height only known after the async data renders). No page scroll.
  const h=el.offsetHeight, w=el.offsetWidth;
  let left=Math.min(ax, window.innerWidth-w-8);
  let top=ay+10;
  if(top+h>window.innerHeight-8) top=ay-h-10;
  el.style.left=Math.max(8,left)+'px'; el.style.top=Math.max(8,top)+'px';
}
// The Control Center anchors to its ROW, not the click point (mo): the panel
// header carries the same codename as the row, so it sits ON that row and
// covers it — no doubled codename, and the window starts high enough to use
// the height it has. Horizontally it opens right of the product photo, which
// with the fixed panel width keeps every tab the same size and place.
// When the panel would run off the bottom, its BOTTOM matches the row instead
// of flipping to an arbitrary gap above (mo).
function ccTop(rowTop,rowH,hdH,panelH,viewH){
  // Pure — see tests. Header centred on the row; if that overflows the
  // viewport, the panel's BOTTOM matches the row's bottom instead.
  let top=rowTop+(rowH-hdH)/2;
  if(top+panelH>viewH-8)top=rowTop+rowH-panelH;
  return Math.max(8,Math.round(top));
}
function placeCC(el){
  const hd=el.querySelector('.cc-hd');
  el.style.left=Math.max(8,Math.min(ctlAX,window.innerWidth-el.offsetWidth-8))+'px';
  el.style.top=ccTop(ctlRowTop,ctlRowH,hd?hd.offsetHeight:32,el.offsetHeight,window.innerHeight)+'px';
}
// Place the window once per open (locked when real content lands), then leave
// it put: re-placing on every tab switch and poll made it hop around as the tab
// bodies differ in size (mo). A drag pins it the same way.
function ctlPlace(lock){
  if(!ctlMoved&&!ctlPlaced)placeCC(document.getElementById('cc'));
  if(lock)ctlPlaced=true;
}
// Drag the window by its title bar to park it beside a toggle. The header is
// rebuilt every render, so drag-start is an inline handler on it; a manual drag
// sets ctlMoved, and ctlPlace() then leaves the window put across tab switches
// and polls. mousemove/mouseup live on the document for the drag's duration.
// ONE drag mechanism for every floating window. Each used to keep its own
// state variable with an identical {dx,dy} computation, and the mousemove
// handler disambiguated them with a ternary — so adding a window meant editing
// the dispatcher too. The drag now carries its own target, and the dispatcher
// never has to learn about a new window again.
function dragStart(id,cx,cy){
  const el=document.getElementById(id); if(!el)return null;
  const r=el.getBoundingClientRect();
  _drag={id:id, dx:cx-r.left, dy:cy-r.top};
  return _drag;
}
function ctlDragStart(e){
  if(e.target.classList&&e.target.classList.contains('cc-x'))return;   // not the close X
  dragStart('cc',e.clientX,e.clientY);
  ctlMoved=true; e.preventDefault();
}
// Drag any floating panel (Fleet Registry, bt scan, messages, guided setup) by
// its title bar, exactly like the Control Center. Delegated rather than wired
// into each header, because every one of those headers is rebuilt on render —
// the guided setup rebuilds its own on every step — and an inline handler would
// have to be re-added correctly in four places forever.
// A standalone function because the interesting part — turning the centring
// transform into real coordinates — is invisible inside a listener, and the
// jump it prevents only shows on a real mouse.
function panDragFrom(t,cx,cy){
  if(!t||!t.closest)return null;
  if(t.classList&&t.classList.contains('reg-x'))return null;   // not the close X
  const hd=t.closest('.reg-hd'); if(!hd)return null;
  const panel=hd.closest('.regpanel'); if(!panel)return null;
  const r=panel.getBoundingClientRect();
  // The panel is centred with translateX(-50%). Dragging sets left/top, so the
  // transform has to become real coordinates first or the window jumps half its
  // own width on the first pixel of movement.
  panel.style.transform='none';
  panel.style.left=r.left+'px';
  panel.style.top=r.top+'px';
  return dragStart(panel.id,cx,cy);
}
document.addEventListener('mousedown',e=>{
  if(panDragFrom(e.target,e.clientX,e.clientY))e.preventDefault();
});
document.addEventListener('mousemove',e=>{
  // One handler, one state: whichever window started the drag named itself.
  const d=_drag; if(!d)return;
  const o=document.getElementById(d.id); if(!o)return;
  const w=o.offsetWidth, h=o.offsetHeight;
  o.style.left=Math.min(Math.max(0,e.clientX-d.dx),window.innerWidth-w)+'px';
  o.style.top=Math.min(Math.max(0,e.clientY-d.dy),window.innerHeight-h)+'px';
});
document.addEventListener('mouseup',()=>{_drag=null;});
// First open of a watch has no client cache, so instead of a "loading…" wait
// paint the server's last-known values immediately — the /stale endpoint reads
// them with no device I/O, so it returns at once (amber, marked stale). The
// slow live fetch then follows and replaces it. cacheHas() guards the race: if
// the live fetch already populated the cache, the late stale paint is dropped.
function paintStale(serial,curSerial,cacheHas,renderFn){
  fetch('/api/watch/'+encodeURIComponent(serial)+'/stale').then(r=>r.json()).then(d=>{
    if(curSerial()===serial && !cacheHas() && d && d.kernel)renderFn(d);
  }).catch(()=>{});
}
function openControl(serial,name,ev,tab,sshIp,mode){
  ev.stopPropagation(); graphReset();      // fresh graphs for a fresh watch, not per tab
  ctlSerial=serial; ctlName=name; ctlAX=ev.clientX; ctlAY=ev.clientY;
  // Row geometry drives the placement; the click point is only the fallback
  // (an orbit row or a caller outside the table has no thumbnail to sit beside).
  const _row=(ev.target&&ev.target.closest)?ev.target.closest('tr'):null;
  const _rr=_row?_row.getBoundingClientRect():null;
  ctlRowTop=_rr?_rr.top:ev.clientY; ctlRowH=_rr?_rr.height:0;
  const _ph=_row?_row.querySelector('.thumbwrap,img.wthumb'):null;
  if(_ph)ctlAX=_ph.getBoundingClientRect().right+10;
  ctlTab=tab||'vit'; ctlMoved=false; ctlPlaced=false;   // a new open re-anchors
  // Reset the click's USB context each open — a codename/battery open carries
  // none, and a stale value from a previous open is exactly what made the
  // Network tab show adb/.2.15 for an SSH watch. bodyNet falls back to the
  // authoritative d.transport/d.ssh_ip when these are null.
  ctlSshIp=(sshIp!=null?sshIp:null); ctlMode=(mode!=null?mode:null);
  ctlDate=null; ctlDateTouched=false; ctlPending.clear();   // fresh clock + no pending writes
  const cc=document.getElementById('cc');
  cc.classList.remove('stale-cc');
  cc.style.display='block';
  if(ctlTab==='bat'){biHistFetch(serial);if(drainHistAll===null)drainHistFetch();}
  if(ctlTab==='set'){settingsFetch(serial);if(wxData===null)wxFetch();if(wxOnWatch[serial]===undefined)wxFetchOnWatch(serial);}
  if(ctlTab==='net')wifiApsFetch();
  if((ctlTab==='diag'||ctlTab==='vit')&&dgData[serial]===undefined)dgFetch(serial);
  if(ctlTab==='ana'&&bcData[serial]===undefined)bcFetch(serial);
  if(ctlCache[serial])renderControl(ctlCache[serial]);   // instant, from the last open
  else{renderControl({});                        // full skeleton, real size, dash values
       paintStale(serial,()=>ctlSerial,()=>!!ctlCache[serial],renderControl);}
  ctlFetch();
}
// The row triggers still open the window on the tab that matches what was
// clicked — codename→System, battery pill→Battery, network badge→Network.
function openCC(s,n,ev){openControl(s,n,ev,'vit');}
function doDump(serial){
  if(!serial) return;
  // The watch is held for the whole copy: a-d-b's own housekeeping would
  // otherwise switch its USB mode mid-transfer, which is exactly how a 3.9 GB
  // read once produced a 0-byte file.
  if(!confirm('Take a full-disk backup of this watch? It runs in the background and can take many minutes. The watch is held until it finishes, so other actions on it will be refused.')) return;
  fetch('/api/watch/'+encodeURIComponent(serial)+'/dump/start',{method:'POST'})
    .then(r=>r.json()).then(d=>{
      if(!d.ok){ toastErr(d.error||'could not start the dump'); return; }
      toast('dump started: '+d.dest);
      refresh();
    });
}

function openNC(s,n,ev,sshIp,mode){openControl(s,n,ev,'net',sshIp,mode);}
function openBI(s,n,ev){openControl(s,n,ev,'bat');}
function ctlTabTo(tab){
  if(!ctlSerial)return;
  ctlTab=tab;                              // no refetch, no graphReset: the poll
  if(tab==='bat'){biHistFetch(ctlSerial);if(drainHistAll===null)drainHistFetch();}   // keeps every metric filling regardless
  if(tab==='set'){settingsFetch(ctlSerial);if(wxData===null)wxFetch();if(wxOnWatch[ctlSerial]===undefined)wxFetchOnWatch(ctlSerial);}
  if(tab==='net')wifiApsFetch();
  if((tab==='diag'||tab==='vit')&&dgData[ctlSerial]===undefined)dgFetch(ctlSerial);
  if(tab==='ana'&&bcData[ctlSerial]===undefined)bcFetch(ctlSerial);
  renderControl(ctlCache[ctlSerial]||null);
}
function ctlFetch(){
  const s=ctlSerial;
  fetch('/api/watch/'+encodeURIComponent(s)).then(r=>r.json()).then(d=>{
    if(ctlSerial!==s)return;
    ctlCache[s]=d;
    // Push EVERY tab's metrics on every poll, so a tab's graph is already full
    // the instant you switch to it — the continuity a single window buys.
    // BUT only for a live poll: a stale poll is the same last-known values
    // repeated (watch off the bus), and pushing those advances the graph with
    // fake live motion. Freeze while stale — keep the real history already drawn.
    if(!d.stale){
      graphPush('load',_load1(d)); graphPush('mem',_memPct(d));
      graphPushRate('rx',d.net_rx); graphPushRate('tx',d.net_tx);
      graphPush('bcap',d.bat_cap==null?null:+d.bat_cap);
      graphPush('bvolt',d.bat_volt?+d.bat_volt/1e6:null);
      graphPush('bcur',d.bat_curr?+d.bat_curr/1000:null);
      graphPush('btemp',d.bat_temp==null?null:+d.bat_temp/10);
    }
    renderControl(d);
    clearTimeout(ctlPoll); ctlPoll=setTimeout(ctlFetch,panelPollMs(d));   // keep live while open
  }).catch(()=>{
    if(ctlSerial!==s)return;
    document.getElementById('cc').innerHTML=ctlChrome(null,`<div class="cc-sec"><span class="err">unreachable</span></div>`);
  });
}
// Shared window frame: title, the tab row, the active tab's body. Every tab
// renders into the same chrome, so the header and tabs never move on a switch.
function ctlChrome(d,body){
  const stale=!!(d&&d.stale);
  const tabs=CTL_TABS.map(([id,label])=>`<button class="cc-tab${ctlTab===id?' on':''}" onclick="ctlTabTo('${id}')">${label}</button>`).join('');
  return `<div class="cc-hd" id="cc-hd" onmousedown="ctlDragStart(event)">${esc(ctlName)} <span class="dim">${esc((d&&d.os)||'')}</span>${pollTag(d)}`+
      (stale?` <span class="warn" title="watch is off the bus — these are the last-known values">stale &middot; last live ${fmtAge(d.last_live_ts)} ago</span>`:'')+
      `<span class="cc-x" onclick="closeControl()">&times;</span></div>`+
    `<div class="cc-tabs">${tabs}</div>`+
    `<div class="cc-body">${body}</div>`+
    (ctlTab==='vit'?`<div class="cc-tgls">`+
      `<button class="cc-tgl" onclick="ccBuzz()" title="vibrate to locate in the dock">Buzz</button>`+
      `<button class="cc-tgl" onclick="doNotify('${jsq((d&&d.serial)||ctlSerial)}')" title="send a test notification to the watch">Notify</button>`+
      `<button class="cc-tgl${d&&d.screen_forced?' scrnon':''}${ctlPending.has('sys:screen')?' cmd-pending':''}" onclick="ccScreen(${d&&d.screen_forced?0:1})" title="${d&&d.screen_forced?'demo mode is ON — the screen is forced on and draining. Click to release.':'force the screen on (mce demo mode — stays on and drains until released!)'}">Screen: ${d&&d.screen_forced?'ON':'OFF'}</button>`+
      `<button class="cc-tgl" onclick="doScreenshot('${jsq((d&&d.serial)||ctlSerial)}')" title="screenshot in a new tab">Shot</button></div>`:'');
}
function renderControl(d){
  const cc=document.getElementById('cc');
  // Never rebuild the panel out from under a text field being typed in (the
  // weather city input): a 3s poll mid-type dropped focus and the text (mo).
  // The graphs still fill (ctlFetch pushed them already); only the DOM refresh
  // is deferred until the field is blurred.
  const a=document.activeElement;
  if(a&&a.tagName==='INPUT'&&cc.contains(a))return;
  cc.classList.toggle('stale-cc',!!(d&&d.stale));
  const body=ctlTab==='set'?bodySet(d):ctlTab==='net'?bodyNet(d):ctlTab==='bat'?bodyBat(d):ctlTab==='diag'?bodyDiagTab():ctlTab==='ana'?bodyAna():ctlTab==='ident'?bodyIdent(d):bodyVit(d);
  cc.innerHTML=ctlChrome(d,body);
  ctlPlace(true);
}
// ── System tab ──────────────────────────────────────────────────────────────
function bodyIdent(d){
  // Who this watch IS: the static facts stacked in one column, the product
  // photo beside them (mo). Wear/capacity moved to Vitals — they are living
  // measurements, not identity.
  d=d||{};
  const cn=(d.geometry&&d.geometry.machine)||ctlName;
  const ident=_sec('Identity',
    _kv('Machine (image)',d.geometry&&d.geometry.machine)+
    _kv('Serial',d.serial)+
    _kv('Bootloader',d.geometry&&d.geometry.bootloader)+
    _kv('Resolution',d.resolution)+
    _kv('OS',d.os)+_kv('Hostname',d.host)+_kv('Timezone',d.tz));
  const vers=_sec('Versions',
    _kv('Kernel',d.kernel)+_kv('Qt',d.qt)+_kv('SoC',(d.soc||'').trim()));
  const shot=cn?`<div class="cc-sec ident-prod"><img class="ident-img" alt="" `+
      `onerror="this.closest('.ident-prod').style.display='none'" `+
      `src="/api/watch-image/${encodeURIComponent(cn)}"></div>`:'';
  return `<div class="cc-cols"><div class="cc-col">${ident}${vers}</div>`+
         `<div class="cc-col ident-right">${shot}</div></div>`;
}

function bodyVit(d){
  // How the watch is doing RIGHT NOW. Vitals and Diag overlap by design (mo):
  // Diag is the deeper Vitals, so the verdict pills and the storage/battery
  // wear facts live here, with the instruments that produce them in Diag.
  d=d||{};
  const hint=d.kernel?'':`<div class="dim" style="padding:2px 10px">reading&hellip; (dashes fill as values arrive)</div>`;
  const mt=+d.memtotal,mf=+d.memfree,memU=mt?Math.round((mt-mf)/1024):null,memT=mt?Math.round(mt/1024):null;
  const freq=_num(d.cpufreq);
  const dfp=(d.df||'').trim().split(/[ \t]+/);
  const storage=dfp.length>=5?`${dfp[2]} / ${dfp[1]} (${dfp[4]})`:null;
  const vit=_sec('Vitals',
    _kvg('Load',d.load,spark('load',0,_ncpu(d),'high'))+
    _kvg('Memory',memU!=null?`${memU} / ${memT} MB`:null,spark('mem',0,100,'high'))+
    _kv('CPU',freq?(freq/1000).toFixed(0)+' MHz':null)+
    _kv('Threads',d.threads)+
    _kv('Storage',storage)+
    _kv('Battery',d.bat_cap!=null&&d.bat_cap!==''?d.bat_cap+'%'+(d.bat_status?' \u00b7 '+d.bat_status:''):null)+
    _kv('Screen',d.screen_forced==null?null:(d.screen_forced?'FORCED ON':'normal'))+
    _kv('Uptime',fmtUp(d.uptime))+
    _kv('Boot reason',d.bootreason));
  const dg=dgData[ctlSerial];
  const pills=docPills();
  const verdict=pills.length
    ? `<div class="cc-sec"><div class="cc-sech">Health <a href="#" class="dim" style="float:right;text-decoration:none" onclick="docRefresh();return false">refresh</a></div>`+
      `<div>${pills.join(' <span class="dim">&middot;</span> ')}</div></div>`
    : `<div class="cc-sec"><div class="cc-sech">Health</div><div class="dim">`+
      ((dg===false)?'reading&hellip;':`<a href="#" style="color:#58a6ff;text-decoration:none" onclick="dgFetch(ctlSerial);return false">run diagnostics</a>`)+`</div></div>`;
  const wear=(dg&&dg.ok)
    ? _sec('Storage &amp; battery wear',
        _kv('Flash wear',(dg.emmc_life||[]).join(' / ')||null)+
        _kv('Reserved blocks',dg.emmc_pre_eol||null)+
        _kv('True capacity',dg.bat_capacity_pct!=null?dg.bat_capacity_pct+'% of design':null)+
        _kv('Boots on record',dg.boots||null))
    : '';
  // The blunt instrument, parked at the foot of Vitals because that is where
  // you end up when something on the watch is stale rather than broken: a
  // freshly installed app the launcher has not noticed, colours it read once
  // at grid build, a QML module loaded for the life of the session.
  const sess = '<div class="cc-sec"><div class="cc-sech">Session</div>'+
    '<div class="dim" style="margin-bottom:4px">Restarts the ceres user session. Use it when a newly installed app does not show, or shows with its old colours \u2014 the launcher reads those once, when it builds its grid.</div>'+
    '<div class="cc-tgls" style="padding:0">'+
      `<button class="cc-tgl${ctlPending.has('sess')?' cmd-pending':''}" onclick="sessionRestart()" title="systemctl restart user@1000 \u2014 takes the whole session with it, so anything running on the watch dies">restart ceres session</button>`+
    '</div></div>';
  return hint+verdict+`<div class="cc-cols"><div class="cc-col">${vit}</div>`+
         (wear?`<div class="cc-col">${wear}</div>`:'')+`</div>`+sess;
}
function sessionRestart(){
  const s=ctlSerial;
  if(!confirm('Restart the ceres session on this watch? The screen blanks for a few seconds and anything running on the watch is killed.'))return;
  ctlPending.add('sess'); renderControl(ctlCache[s]||{});
  fetch('/api/watch/'+encodeURIComponent(s)+'/session/restart',{method:'POST'})
    .then(r=>r.json()).then(d=>{
      ctlPending.delete('sess');
      if(!d.ok)alert('session restart failed: '+(d.error||'?'));
      setTimeout(ctlFetch,6000);   // it needs a moment to come back
    }).catch(()=>{ctlPending.delete('sess');ctlFetch();});
}

// Diag tab: the a-d-b-doctor dataset (kernel diagnostics without on-watch
// tools), fetched once per serial like the Boot tab.
let dgData={};
function dgFetch(serial){
  dgData[serial]=false;
  fetch('/api/watch/'+encodeURIComponent(serial)+'/diag').then(r=>r.json()).then(d=>{
    dgData[serial]=d;
    if(ctlSerial===serial&&(ctlTab==='diag'||ctlTab==='ana'||ctlTab==='vit'))renderControl(ctlCache[serial]||{});
  }).catch(()=>{dgData[serial]={ok:false,error:'fetch failed'};
    if(ctlSerial===serial&&(ctlTab==='diag'||ctlTab==='ana'||ctlTab==='vit'))renderControl(ctlCache[serial]||{});});
}
function dgHtml(d){
  const S=(t,inner)=>'<div class="cc-sec"><div class="cc-sech">'+t+'</div>'+inner+'</div>';
  const sus=d.suspend?('suspends: <b class="'+(d.suspend.success>0?'':'err')+'">'+d.suspend.success+'</b> ok / '+d.suspend.fail+' failed this boot'):'suspend stats unreadable';
  let wk='';(d.wakeup_sources||[]).filter(w=>w.total_ms>0||w.prevent_ms>0||w.active_count>0).slice(0,8).forEach(w=>{
    wk+='<div class="bc-row"><span class="bc-n" title="'+esc(w.name)+'">'+esc(w.name)+'</span>'+
        '<span class="dim" style="flex:1">'+w.active_count+'&times; &middot; '+(w.total_ms/1000).toFixed(1)+'s active</span>'+
        '<span class="bc-t"'+(w.prevent_ms>0?' style="color:#d29922"':'')+'>'+(w.prevent_ms/1000).toFixed(1)+'s</span></div>';});
  let fr='';(d.freq_residency||[]).forEach(f=>{
    fr+='<div class="bc-row"><span class="bc-n">'+f.mhz+' MHz</span>'+
        '<span class="bc-track"><span class="bc-bar" style="left:0;width:'+Math.max(f.pct,0.5)+'%"></span></span>'+
        '<span class="bc-t">'+f.pct+'%</span></div>';});
  const em=(d.emmc_life||[]).length?_kv('Flash wear',d.emmc_life.join(' / '))+_kv('Reserved blocks',d.emmc_pre_eol||null):_kv('Flash wear',null);
  const cap=d.bat_capacity_pct!=null?_kv('True capacity',d.bat_capacity_pct+'% of design'):'';
  let fails=(d.failed_units||[]).length?'<div class="err">'+d.failed_units.map(esc).join('<br>')+'</div>':'<span class="dim">none</span>';
  let irq='';(d.top_irqs||[]).forEach(i=>{irq+='<div class="bc-row"><span class="bc-n">irq '+esc(i.irq)+'</span><span class="dim" style="flex:1">'+esc(i.desc)+'</span><span class="bc-t">'+(i.count>1e6?(i.count/1e6).toFixed(1)+'M':i.count)+'</span></div>';});
  // d.errors===null means the journal REFUSED us, which is not the same
  // finding as an empty journal and must never render as one. SailfishOS hits
  // it on every device: a-d-b logs in as the session user there and cannot
  // escalate, so the fix is on the device, not here.
  let errs=d.errors===null
    ?'<span class="dim">journal not readable by this login &mdash; needs the journal group on this device</span>'
    :((d.errors||[]).length?'<div class="dim" style="font-size:10px;white-space:pre-wrap;word-break:break-all">'+d.errors.map(esc).join('\\n')+'</div>':'<span class="dim">no errors this boot</span>');
  return S('Sleep &middot; '+sus,wk||'<span class="dim">no wakeup accounting</span>')+
    S('CPU residency',fr||'<span class="dim">no cpufreq stats</span>')+
    S('Failed units',fails)+
    S('Top interrupt counters (since boot)',irq||'<span class="dim">unreadable</span>')+
    (d.psi?S('Pressure stall (PSI)','<div class="dim" style="font-size:10px;white-space:pre-wrap">'+d.psi.map(esc).join('\\n')+'</div>'):'')+
    S('Error log digest',errs);
}

// Boot tab: systemd's boot accounting, fetched once per serial (bcData cache
// survives the 3s re-render; a fresh boot is re-read via the refresh link).
let bcData={};        // serial -> bootchart payload, false while in flight
function bcFetch(serial){
  bcData[serial]=false;
  fetch('/api/watch/'+encodeURIComponent(serial)+'/bootchart').then(r=>r.json()).then(d=>{
    bcData[serial]=d;
    if(ctlSerial===serial&&(ctlTab==='diag'||ctlTab==='ana'||ctlTab==='vit'))renderControl(ctlCache[serial]||{});
  }).catch(()=>{bcData[serial]={ok:false,error:'fetch failed'};
    if(ctlSerial===serial&&(ctlTab==='diag'||ctlTab==='ana'||ctlTab==='vit'))renderControl(ctlCache[serial]||{});});
}
// Diag + Analysis tabs (split from the too-tall Doctor, mo): Diag = verdict
// pills + the doctor dataset; Analysis = the boot waterfall. Collapse state
// is shared app-wide; Settings seeds with only the Clock open.
let ccOpen=new Set(['set-clock']);
function ccSecToggle(id){if(ccOpen.has(id))ccOpen.delete(id);else ccOpen.add(id);renderControl(ctlCache[ctlSerial]||{});}
function _clps(id,title,inner){
  const open=ccOpen.has(id);
  return '<div class="cc-sec"><div class="cc-sech" style="cursor:pointer" onclick="ccSecToggle(&#39;'+id+'&#39;)">'+(open?'&#9660;':'&#9654;')+' '+title+'</div>'+(open?inner:'')+'</div>';
}
function docRefresh(){delete bcData[ctlSerial];delete dgData[ctlSerial];bcFetch(ctlSerial);dgFetch(ctlSerial);renderControl(ctlCache[ctlSerial]||{});}
function docPills(){
  const bc=bcData[ctlSerial],dg=dgData[ctlSerial],pills=[];
  if(dg&&dg.ok){
    if(dg.suspend)pills.push(dg.suspend.success>0?'sleeps &#10003;':'<span class="err">never suspends</span>');
    if((dg.emmc_life||[]).length)pills.push('flash '+esc(dg.emmc_life[0]));
    const nf=(dg.failed_units||[]).length;
    pills.push(nf?'<span class="err">'+nf+' failed unit'+(nf>1?'s':'')+'</span>':'units &#10003;');
  }
  if(bc&&bc.ok&&bc.finish_s)pills.push('boot '+bc.finish_s.toFixed(1)+'s');
  return pills;
}
let benchLog={};
function _benchSay(serial,line){
  var a=benchLog[serial]||[]; a.push(line);
  benchLog[serial]=a.slice(-14);
  if(ctlSerial===serial&&ctlTab==='ana')renderControl(ctlCache[serial]||{});
}
function benchApp(action){
  const s=ctlSerial;
  if(action==='remove'&&!confirm('Remove benchymark from this watch?'))return;
  _benchSay(s,action+'...');
  fetch('/api/watch/'+encodeURIComponent(s)+'/bench/app/'+action,{method:'POST'})
    .then(r=>r.json()).then(d=>{
      if(!d.ok){_benchSay(s,action+' failed: '+(d.error||'?'));return;}
      if(action==='results'){
        _benchSay(s,'run '+(d.finished||'')+' scene v'+(d.scene||'?')+' @'+(d.resolution||'?'));
        (d.phases||[]).forEach(p=>_benchSay(s,'  '+p.phase+'  avg '+p.avg+'  min '+p.min));
      }else _benchSay(s,action+' ok'+(d.installed?': '+d.installed:''));
    }).catch(()=>_benchSay(s,action+' failed'));
}
// A device sysfs can see but adb/fastboot cannot name. Without this the row
// says EMPTY while a watch sits on the port — how a fastboot catfish and the
// ASUS 0afe presentations stayed invisible for a whole night.
function devLabel(p){
  if(!p.dev_link)return '';
  const who=p.dev_serial?esc(p.dev_serial):(p.dev_id?esc(p.dev_id):'device');
  if(p.dev_stale)
    return `<span class="dim" title="A leftover node: sysfs still carries this serial here, but adb is talking to that watch down another port. The hub never announced the move. Harmless, and it clears on the next hub power cycle.">${who} <b>stale node</b></span>`;
  if(p.dev_unconfigured)
    return `<span class="warn" title="Enumerated but the kernel never configured it — classic xHCI device-slot exhaustion: the device is on the bus and unusable. Free a slot (power a port off) and cycle this one.">${who} <b>unconfigured</b></span>`;
  const t={adb:'ADB interface present on the bus (the adb server may still not list it)',
           fastboot:'fastboot interface present on the bus',
           rndis:'RNDIS / SSH-over-USB (developer mode)',
           storage:'mass-storage only',
           unknown:'enumerated, but advertising no interface we recognise'}[p.dev_link]||'';
  return `<span class="dim" title="${t}">${who} <span style="opacity:.7">${esc(p.dev_link)}</span></span>`;
}

function renderSlots(s){
  const el=document.getElementById('slots');
  if(!el)return;
  if(!s||!s.max){el.textContent='';el.className='';return;}
  const free=s.max-s.used;
  el.className=free<=0?'full':(free<=4?'warn':'');
  let t=`USB slots ${s.used}/${s.max}`;
  if(s.max_powered_ports)t+=` \u00b7 powered ${s.powered_ports}/${s.max_powered_ports}`;
  el.textContent=t;
  el.title=free<=0
    ?'Out of xHCI device slots. Every device on the bus takes one, hubs included, so a cascaded hub tree spends a dozen before any watch appears. Past the limit the controller enumerates a device and never configures it — it looks present and broken. Power a port off to free one.'
    :`${free} device slot(s) left on the USB controller (buses ${(s.buses||[]).join(', ')}). Hubs consume these too, not just watches.`;
}

function bodyDiagTab(){
  const dg=dgData[ctlSerial],pills=docPills();
  let h='<div class="cc-sec"><div class="cc-sech">Diagnostics <a href="#" class="dim" style="float:right;text-decoration:none" onclick="docRefresh();return false" title="re-read all diagnostics">refresh</a></div>'+
    '<div style="margin:2px 0 6px">'+(pills.length?pills.join(' <span class="dim">&middot;</span> '):'<span class="dim">reading&hellip;</span>')+'</div></div>';
  if(dg===undefined||dg===false)h+='<div class="cc-sec"><span class="dim">reading&hellip;</span></div>';
  else if(!dg.ok)h+='<div class="cc-sec"><span class="dim">'+esc(dg.error||'unavailable')+'</span></div>';
  else h+=dgHtml(dg);
  return h;
}
function bodyAna(){
  const bc=bcData[ctlSerial];
  let h='<div class="cc-sec"><div class="cc-sech">FPS benchmark</div>'+
    '<div class="dim" style="margin-bottom:4px">benchymark holds the screen itself, runs its phases and writes its results to the watch. Install it, start it, then read the run back.</div>'+
    '<div class="cc-tgls" style="padding:0">'+
      '<button class="cc-tgl" onclick="benchApp(&#39;install&#39;)" title="push the built ipk and opkg-install it (force-reinstall)">Install</button>'+
      '<button class="cc-tgl" onclick="benchApp(&#39;start&#39;)" title="launch it in the watch session">Start</button>'+
      '<button class="cc-tgl" onclick="benchApp(&#39;stop&#39;)" title="kill it">Stop</button>'+
      '<button class="cc-tgl" onclick="benchApp(&#39;results&#39;)" title="read the last completed run back from the watch">Results</button>'+
      '<button class="cc-tgl" onclick="benchApp(&#39;remove&#39;)" title="opkg-remove it from the watch">Remove</button>'+
    '</div><div id="benchlog" class="dim" style="font:11px monospace;margin-top:6px">'+(benchLog[ctlSerial]||[]).map(esc).join('<br>')+'</div></div>'+
    '<div class="cc-sec"><div class="cc-sech">Boot analysis <a href="#" class="dim" style="float:right;text-decoration:none" onclick="delete bcData[ctlSerial];bcFetch(ctlSerial);renderControl(ctlCache[ctlSerial]||{});return false" title="re-read after a fresh boot">refresh</a></div></div>';
  if(bc===undefined||bc===false)h+='<div class="cc-sec"><span class="dim">reading boot accounting&hellip;</span></div>';
  else if(!bc.ok)h+='<div class="cc-sec"><span class="dim">'+esc(bc.error||'unavailable')+'</span></div>';
  else h+='<div class="cc-sec">'+bcHtml(bc)+'</div>';
  return h;
}

function bcHtml(d){
  // Aligned with systemd-analyze plot's grammar (checked against the real
  // SVG): axis BOUNDED to the boot window, a kernel band first, per unit an
  // activation segment plus a faint running band to the window edge, and
  // second-gridlines. Units (re)started after boot are excluded — one of
  // them once stretched the axis to hours and crushed every bar (catfish).
  const fin=d.finish_s||0,us=d.userspace_s||0;
  const all=d.units||[],chain=d.critical_chain||[];
  const span=Math.max(fin*1.05,us,0.1);
  const inWin=all.filter(u=>u.start_s<=span);
  const late=all.length-inWin.length;
  const units=inWin.filter(u=>u.dur_s>=0.05||chain.includes(u.unit));
  const step=span>60?10:span>25?5:span>12?2:1;
  let ticks='';for(let t=0;t<=span;t+=step)ticks+='<span style="position:absolute;left:'+(t/span*100).toFixed(1)+'%">'+t+'s</span>';
  const grid='background:repeating-linear-gradient(to right,#1b2129 0,#1b2129 1px,transparent 1px,transparent '+(step/span*100).toFixed(2)+'%)';
  let h='<div class="dim" style="margin:2px 0 6px">kernel '+us.toFixed(1)+'s &middot; userspace '+Math.max(fin-us,0).toFixed(1)+'s &middot; finished '+fin.toFixed(1)+'s</div>';
  if(chain.length)h+='<div class="dim" style="margin:0 0 6px" title="the After= dependency chain that gated this boot — each unit waited for the previous">chain: <span class="bc-chain">'+chain.map(u=>esc(u.replace(/[.]service$/,''))).join(' &rarr; ')+'</span></div>';
  h+='<div class="bc-row"><span class="bc-n"></span><span class="bc-axis" style="position:relative">'+ticks+'</span><span class="bc-t"></span></div>';
  h+='<div class="bc-row"><span class="bc-n">kernel</span><span class="bc-track" style="'+grid+'"><span class="bc-bar bc-kern" style="left:0;width:'+(us/span*100).toFixed(1)+'%"></span></span><span class="bc-t">'+us.toFixed(1)+'s</span></div>';
  units.forEach(u=>{
    const crit=chain.includes(u.unit);
    const l=(u.start_s/span*100),w=Math.max(u.dur_s/span*100,0.5);
    const runL=Math.min(l+w,100),runW=Math.max(100-runL,0);
    h+='<div class="bc-row"><span class="bc-n" title="'+esc(u.unit)+(u.after&&u.after.length?' — after: '+esc(u.after.join(' ')):'')+'">'+esc(u.unit.replace(/[.]service$/,''))+'</span>'+
       '<span class="bc-track" style="'+grid+'">'+
         '<span class="bc-run" style="left:'+runL.toFixed(1)+'%;width:'+runW.toFixed(1)+'%"></span>'+
         '<span class="bc-bar'+(crit?' bc-crit':'')+'" style="left:'+l.toFixed(1)+'%;width:'+w.toFixed(1)+'%"></span></span>'+
       '<span class="bc-t">'+u.dur_s.toFixed(2)+'s</span></div>';});
  if(!units.length)h+='<div class="dim">no per-service spans recorded this boot</div>';
  if(late>0)h+='<div class="dim" style="margin-top:4px">'+late+' unit(s) (re)started after boot — not shown</div>';
  return h;
}

function ccBuzz(){fetch('/api/watch/'+encodeURIComponent(ctlSerial)+'/buzz',{method:'POST'}).then(()=>toast('buzzed'));}
function ccScreen(on){ctlPending.add('sys:screen');renderControl(ctlCache[ctlSerial]||{});setTimeout(()=>{ctlPending.delete('sys:screen');},2600);fetch('/api/watch/'+encodeURIComponent(ctlSerial)+'/screen/'+(on?'on':'off'),{method:'POST'}).then(()=>{toast(on?'screen forced on \u2014 release it when done!':'screen released');ctlFetch();refresh();});}
function releaseScreen(s){fetch('/api/watch/'+encodeURIComponent(s)+'/screen/off',{method:'POST'}).then(()=>{toast('screen released');refresh()});}
function releaseAllScreens(){fetch('/api/screen/release-all',{method:'POST'}).then(r=>r.json()).then(d=>{toast('released '+((d.released||[]).length)+' screen(s)');refresh()});}
function ccSyncTime(){
  const b=document.getElementById('cc-time');if(b)b.textContent='syncing…';
  fetch('/api/watch/'+encodeURIComponent(ctlSerial)+'/settime',{method:'POST'})
    .then(()=>setTimeout(()=>{const bb=document.getElementById('cc-time');if(bb){bb.textContent='✓ synced';bb.classList.add('done');}ctlFetch();},700));
}
// ── Weather (fleet-wide location, host-fetched, synced to a watch) ───────────
// One location for the fleet; the host fetches Open-Meteo and can write it to a
// watch's weather dconf. Icons are the watch's own ios-* weather art mapped from
// the OWM condition code. wxData is global (weather is not per-watch), fetched
// once on demand and cached.
const WXICONS={
 sunny:'<path d="M248 400h16v64h-16zm0-352h16v64h-16zM48 248h64v16H48zm352 0h64v16h-64zM148.452 352.163l11.313 11.314-45.254 45.254-11.314-11.313zM397.49 103.262l11.313 11.313-45.255 45.255-11.313-11.314zM159.905 148.52l-11.314 11.313-45.254-45.254 11.313-11.314zM408.67 397.421l-11.313 11.314-45.255-45.255 11.314-11.313zM256 160c-52.9 0-96 43.1-96 96s43.1 96 96 96 96-43.1 96-96-43.1-96-96-96z"/>',
 partlysunny:'<path d="M160 64h16v54h-16zM16 208h55v16H16zm43.5-90.6 11-11.1 31.4 31.5-11 11.1zm179.9 30.5-11-11.1 31.3-31.5 11.1 11.1zM72.5 320.7l-11-11.1 31.4-31.5 11 11.1zM165 138.3c-40.5 0-73.3 32.8-73.3 73.3 0 36.8 27.1 67.3 62.5 72.5 0 0-1.2-42.9 18.9-72.9s51.8-42 51.8-42c-13.4-18.7-35.2-30.9-59.9-30.9z"/><path d="M403.3 259.2h-2.4c-3.1 0-6.1 0-9 .4-11.3-50.3-56.1-88.2-109.7-88.2-14.6 0-28.6 2.8-41.4 7.9-5.1 2-10 4.4-14.7 7.1-32 18.5-54.1 52.4-56.2 91.6-.1 2.1-.2 4.1-.2 6.2 0 3.4.2 6.8.5 10.1 0 .4.1.8.1 1.1-37.9 3.4-67.6 37.1-67.6 76 0 41.1 33.3 76.7 74.3 76.7h226.4c51.2 0 92.7-43.4 92.7-94.8-.1-51.4-41.6-94.1-92.8-94.1z"/>',
 cloudy:'<path d="M236 96c-70 0-127.8 59.7-127.8 130.8 0 4.3.3 8.6.8 12.8-43.2 3.9-77 44-77 88.4 0 47 37.9 88 84.6 88h257.8c58.3 0 105.6-49.4 105.6-108s-47.3-108.8-105.6-108.8c-2.3 0-4.8-.2-7.2-.2-2.1 0-4.2 0-6.1.1C349.3 145.6 306 96 236 96z"/>',
 rainy:'<path d="m374.4 143.2-13.3-.1C349.3 89.6 306 48 236 48S108.2 99.7 108.2 170.8l.3 4.8C66.2 181.2 32 220.1 32 264.5c0 47 37.9 88.5 84.6 88.5h10.6l-37.4 50.7c-2.6 3.6-1.8 8.3 1.8 10.9 1.3 1 2.9 1.4 4.4 1.4 2.3 0 5.1-.6 6.8-2.9L147 353h61.4l-72.3 99c-2.6 3.6-2.2 8 1.4 10.6 1.3 1 3.3 1.4 4.8 1.4 3.7 0 6.1-1.3 7.8-3.6l78-107.4h61.1l-37.3 50.7c-2.6 3.6-1.8 8.3 1.8 10.9 1.3 1 2.9 1.4 4.4 1.4 2.3 0 5.1-.6 6.8-2.9L309 353h61.4l-72.3 99c-2.6 3.6-2.1 7.8 1.5 10.3 1.3 1 3.2 1.7 4.7 1.7 2.3 0 5.1-.8 6.8-3.1l80.1-110.3c50.4-8.4 88.9-53.7 88.9-106.6-.1-58.6-47.4-100.8-105.7-100.8z"/>',
 snow:'<path d="m435.7 341.5-29.1-17c10.7-10.4 22.7-15.4 22.8-15.5 8.3-3.3 12.6-12.6 9.8-21-2.1-6.5-8.2-10.9-15-10.9-2.1 0-4.1.4-6 1.2-2.5 1-23.5 9.9-40.3 29.5L290.1 256l87.9-51.8c17.1 20.1 39.2 29.1 40.3 29.6 1.9.8 4 1.2 6 1.2 6.8 0 12.8-4.4 15-10.9 2.8-8.5-1.5-17.7-9.8-21-.1-.1-12.2-5.1-22.9-15.5l29.1-17c7.9-4.6 10.6-14.8 6.1-22.8-3-5.2-8.5-8.4-14.4-8.4-2.9 0-5.8.8-8.3 2.3l-29 16.9c-3.5-14.5-1.8-27.5-1.8-27.6 1.3-8.9-4.5-17.3-13.2-19.1-1.1-.2-2.2-.3-3.3-.3-7.8 0-14.3 5.6-15.6 13.4l-.1.3c-2.4 10.4-3.1 30.8 3.5 50.9L273 227.3V123.7c25-4.7 41.8-16.3 44.4-18.4 4.2-3.3 6.9-8.1 7.4-12.8.3-3.8-.9-7.5-3.3-10.3-3.2-3.6-8.4-5.6-14.3-5.6-4.4 0-8.4 1.2-11.4 3.4-1.4.9-8.8 6.5-22.8 10.5V56.7c0-9-7.8-16.7-17-16.7s-17 7.6-17 16.7v33.7c-11-3.7-18.6-8.7-22.7-11.4-4.1-2.8-9.1-4.2-12.1-4.2-2.9 0-9.8.1-13.7 6.6-3 4.9-2.8 9.2-2.4 11.8.5 2.9 1.9 6.3 5.5 10.2 3.6 3.9 23.4 16.1 45.4 20.3v103l-91.6-51.3c9.4-26 7.4-49.9 7.4-50.2-1.2-8.2-7-13.7-14.6-13.7-1.1 0-2.2.1-3.2.3-8.5 1.8-14 10-12.7 19.1.1.6 1.9 13.3-1.6 27.6l-29.8-16.9c-2.5-1.5-5.4-2.3-8.3-2.3-5.9 0-11.4 3.2-14.4 8.4-4.5 7.9-1.8 18.1 6.1 22.8l29.1 17c-10.7 10.3-22.7 15.4-22.8 15.5-8.3 3.3-12.6 12.6-9.8 21 2.1 6.5 8.2 10.9 15 10.9 2.1 0 4.1-.4 6-1.2 1-.4 23.1-9.5 40.3-29.6l89.9 51.8-89.9 51.8c-16.7-19.7-37.7-28.5-40.3-29.5-1.9-.8-4-1.2-6-1.2-6.8 0-12.8 4.4-15 10.9-2.8 8.5 1.5 17.7 9.7 21 .1.1 12.2 5.2 22.9 15.5l-29.1 17c-7.9 4.6-10.6 14.8-6.1 22.8 3 5.2 8.5 8.4 14.4 8.4 2.9 0 5.8-.8 8.3-2.3l29-16.9c3.5 14.5 1.8 27.5 1.8 27.6-1.3 8.9 4.5 17.2 13.2 19.1 1.1.2 2.2.3 3.3.3 7.9 0 14.5-5.8 15.6-13.7.5-3.4 3.2-26.8-5.4-50.2l88.6-51.3v103c-21 4.2-39.8 16.4-45.4 21.3l-.1.1c-2.9 2.3-4.6 5.6-4.9 9.3-.4 4.6 1.4 9.6 5.1 13.7 1.2 1.4 5 5.6 10.8 5.6 3.1 0 6.1-1.2 9.2-3.6l.5-.4c1-.9 13-8.8 25-12.7v33.7c0 9 7.8 16.7 17 16.7s17-7.6 17-16.7v-33.9c15 4 22.2 10.6 23.8 11.6 2.9 2.2 6.8 3.3 10.9 3.3 5.6 0 10.6-2 13.7-5.6 2.3-2.7 3.5-6.1 3.2-9.6-.4-4.7-3.5-9.7-8.1-13.4-.2-.2-16.5-14.4-43.5-19.4V285.7l86.6 51.1c-7.2 21.3-4.8 41.6-3.3 49.8v.2c1.2 7.8 6.3 13.6 14.5 13.6 1.1 0 2.2-.1 3.3-.3 8.8-1.8 14.9-10.3 13.7-19-.1-.8-1.4-13.6 2-27.8l29.1 17.1c2.5 1.5 5.4 2.5 8.3 2.5 6 0 11.5-3.4 14.4-8.6 4.5-7.8 1.8-18.2-6.1-22.8z"/>',
 thunderstorm:'<path d="m374.4 141.9-13.3-.1C349.4 88.2 306 48 236 48S108.2 98.4 108.2 169.5l.3 4.8C66.3 179.9 32 219.6 32 264c0 47 37.9 88 84.7 88h96.8l8.6-32h-70.9l4.3-19.5 32-144 2.8-12.5h135.9l-6.2 20.6-17.8 59.4H370l-15.4 24.5L289.4 352H367c72 0 113-52 113-110 0-58.6-47.3-100.1-105.6-100.1z"/><path d="M341 240h-60.3l24-80H203l-32 144h72l-42.9 160z"/>'
};
function wxIcon(id){id=+id;
  if(id>=200&&id<300)return 'thunderstorm';
  if(id===511||(id>=600&&id<700))return 'snow';
  if(id>=300&&id<600)return 'rainy';
  if(id>=700&&id<800)return 'cloudy';
  if(id===800)return 'sunny';
  if(id===801)return 'partlysunny';
  return 'cloudy';
}
let wxData=null, wxOnWatch={};   // wxData = incoming forecast (global); wxOnWatch = per-serial stored
function wxFetch(){
  fetch('/api/weather').then(r=>r.json()).then(d=>{
    wxData=d;
    if(ctlSerial&&ctlTab==='set')renderControl(ctlCache[ctlSerial]||{});
  }).catch(()=>{});
}
function wxFetchOnWatch(serial){
  wxOnWatch[serial]=null;   // "reading…" until it lands
  fetch('/api/watch/'+encodeURIComponent(serial)+'/weather-on-watch').then(r=>r.json()).then(d=>{
    wxOnWatch[serial]=(d&&d.ok)?d.weather:{};
    if(ctlSerial===serial&&ctlTab==='set')renderControl(ctlCache[serial]||{});
  }).catch(()=>{wxOnWatch[serial]={};});
}
function wxSetLocation(){
  const inp=document.getElementById('wxcity'); if(!inp||!inp.value.trim())return;
  const city=inp.value.trim(); inp.blur();   // let the panel re-render with the result
  toast('locating '+city+'\\u2026');
  fetch('/api/weather/location/'+encodeURIComponent(city),{method:'POST'}).then(r=>r.json()).then(d=>{
    if(d.ok){toast('location: '+d.location.city);wxData=null;wxFetch();}
    else toastErr(d.error||'city not found');
  }).catch(()=>toastErr('set location failed'));
}
function wxSync(serial){
  toast('syncing weather\\u2026');
  fetch('/api/watch/'+encodeURIComponent(serial)+'/weather-sync',{method:'POST'}).then(r=>r.json()).then(d=>{
    toastRes(d.ok, ('weather synced'+(d.city?': '+d.city:'')), ('weather sync failed'+(d.error?' \\u2014 '+d.error:'')));
    if(d.ok)wxFetchOnWatch(serial);   // refresh the on-watch line to what we just wrote
  }).catch(()=>toastErr('weather sync failed'));
}
function _wxOnWatchLine(){
  const w=ctlSerial?wxOnWatch[ctlSerial]:undefined;
  if(w===undefined)return '';
  if(w===null)return `<div class="wx-onwatch dim">on watch: reading&hellip;</div>`;
  const has=w.city||(w.days&&w.days.length);
  if(!has)return `<div class="wx-onwatch dim">on watch: nothing stored yet</div>`;
  const d0=(w.days&&w.days[0])||{};
  const t=(d0.min_k!=null&&d0.max_k!=null)?` ${d0.min_k-273}\\u00b0 / ${d0.max_k-273}\\u00b0`:'';
  const age=w.timestamp?` <span class="dim">&middot; ${fmtAge(w.timestamp)} old</span>`:'';
  return `<div class="wx-onwatch">on watch: <b>${esc(w.city||'?')}</b>${t}${age}</div>`;
}
function bodyWeather(){
  if(!wxData)return '';   // not fetched yet — the System tab triggers wxFetch
  const loc=wxData.location, days=wxData.days||[];
  const setter=`<div class="wx-set"><input id="wxcity" class="wx-in" placeholder="set city\\u2026" onkeydown="if(event.key==='Enter')wxSetLocation()"><button class="cc-act mini" onclick="wxSetLocation()">Set</button></div>`;
  if(!loc||!days.length){
    return `<div class="cc-sec"><div class="cc-sech">Weather</div>`+
      `<div class="wx-none">${loc?esc(loc.city)+' \\u2014 no forecast':'no location set'}</div>${_wxOnWatchLine()}${setter}</div>`;
  }
  const d0=days[0], icon=`<svg class="wxi" viewBox="0 0 512 512">${WXICONS[wxIcon(d0.id)]||''}</svg>`;
  return `<div class="cc-sec"><div class="cc-sech">Weather</div>`+
    `<div class="wx-row">${icon}<div class="wx-t"><div class="wx-temp">${d0.min_c}\\u00b0 / ${d0.max_c}\\u00b0</div>`+
      `<div class="wx-city">${esc(loc.city)} <span class="dim">will sync</span></div></div>`+
      `<button class="cc-act mini" onclick="wxSync('${jsq(ctlSerial)}')" title="write this forecast to the watch">Sync to watch</button></div>`+
    `${_wxOnWatchLine()}${setter}</div>`;
}

// ── Network tab ─────────────────────────────────────────────────────────────
// Addresses, links, the WiFi/BT toggles and the USB IP/mode switch — the detail
// that would crowd the System view. The USB-mode toggle lives here, a deliberate
// click rather than the misclick-prone inline badge.
function bodyNet(d){
  d=d||{};
  const mb=x=>{const n=_num(x);return n==null?null:(n/1048576).toFixed(2)+' MB';};
  const phone=(+d.btcount>0)?(d.btmac||'connected'):'none';
  // The link that answered (d.transport) is the watch's real USB gadget mode;
  // ctlMode/ctlSshIp only override it transiently right after a manual switch.
  const mode=ctlMode||d.transport||'adb', isSsh=mode==='ssh';
  const usbip=ctlSshIp||d.ssh_ip||(isSsh?'192.168.13.37':'192.168.2.15');
  // Grouped per network device (mo): WiFi · Bluetooth · USB, each its own
  // section. BT adapter flags come from hciconfig: ISCAN = discoverable,
  // PSCAN = connectable — derived here, absent (—) when unreadable.
  const flags=d.bt_flags||'';
  const btup=flags.indexOf('UP')>=0,disco=flags.indexOf('ISCAN')>=0,connb=flags.indexOf('PSCAN')>=0;
  const sig=d.wifi?_num(d.wifi_signal)||null:null;   // 0/absent = no reading, not 0 dBm
  const wifiSec=_sec('WiFi',
    _kv('State',d.wifi==null?null:(d.wifi?'on':'off'))+
    _kv('Network',d.wifi_ssid||null)+
    _kv('Signal',sig!=null?sig+' dBm':null)+
    _kv('IP',d.ip)+_kv('MAC',d.wlanmac)+
    _kvg('RX / TX',(mb(d.net_rx)||'0')+' / '+(mb(d.net_tx)||'0'),spark('rx',0,500000,'high')+spark('tx',0,500000,'high')));
  const btSec=_sec('Bluetooth',
    _kv('State',d.bluetooth==null?null:(d.bluetooth?'on':'off'))+
    _kv('Adapter',flags?(btup?'up':'down'):null)+
    _kv('Discoverable',flags?(disco?'yes':'no'):null)+
    _kv('Connectable',flags?(connb?'yes':'no'):null)+
    _kv('Name',d.bt_name||null)+
    _kv('Phone',phone)+_kv('MAC',d.btmac_self));
  const usbSec=_sec('USB',
    _kv('Mode',isSsh?'SSH (developer)':'ADB')+
    _kv('Host link IP',usbip)+
    _kv('Watch iface IP',d.usb_ifip||null)+
    _kv('Serial',d.serial));
  const tgl=(t,l,on)=>`<button class="cc-tgl${on?' on':''}${ctlPending.has('net:'+t)?' cmd-pending':''}" onclick="ncToggle('${t}',${on?0:1})">${l}: ${on?'ON':'OFF'}</button>`;
  const modeToggle=isSsh
    ? `<button class="cc-tgl" onclick="switchAdb('${jsq(d.serial||ctlSerial)}')" title="switch this watch's USB gadget back to ADB">USB &#8594; ADB</button>`
    : `<button class="cc-tgl" onclick="switchSsh('${jsq(d.serial||ctlSerial)}')" title="switch this watch's USB gadget to SSH/developer mode">USB &#8594; SSH</button>`;
  // Lend this watch a network another watch already joined. Offered only when
  // the rig actually holds a credential, and not for the SSID it is already
  // on — a button that would be a no-op should not be there at all.
  let wifiSetup='';
  const ap=(wifiAps||[])[0];
  if(ap&&ap.ssid!==d.wifi_ssid)
    wifiSetup=`<button class="cc-tgl" onclick="wifiProvision(${JSON.stringify(ap.ssid).replace(/"/g,'&quot;')})" title="Copy the saved credential for this network onto the watch, re-keyed to its own WiFi MAC, and reconnect. Taken from ${esc(ap.source)}'s backup.">set up WiFi to ${esc(ap.ssid)}</button>`;
  return `<div class="cc-cols"><div class="cc-col">${btSec}${usbSec}</div><div class="cc-col">${wifiSec}</div></div>`+
    `<div class="cc-tgls">${tgl('wifi','WiFi',d.wifi)}${tgl('bluetooth','BT',d.bluetooth)}${modeToggle}${wifiSetup}</div>`;
}
// Fetched once: the set of networks the rig can lend out changes only when a
// backup is taken.
let wifiAps=null;
function wifiApsFetch(){
  if(wifiAps!==null)return;
  wifiAps=[];
  fetch('/api/wifi/aps').then(r=>r.json())
    .then(d=>{wifiAps=d.aps||[];if(ctlSerial&&ctlTab==='net')renderControl(ctlCache[ctlSerial]||{});})
    .catch(()=>{});
}
function wifiProvision(ssid){
  const s=ctlSerial;
  if(!confirm('Set up WiFi to '+ssid+' on this watch? connman is stopped briefly while the credential is written, then restarted.'))return;
  ctlPending.add('net:wifi'); renderControl(ctlCache[s]||{});
  fetch('/api/watch/'+encodeURIComponent(s)+'/wifi/provision',
        {method:'POST',headers:{'Content-Type':'application/json'},
         body:JSON.stringify({ssid:ssid})})
    .then(r=>r.json()).then(d=>{
      ctlPending.delete('net:wifi');
      if(!d.ok){toastErr('WiFi setup failed: '+(d.error||'?'));}
      else if(d.warning){toastErr(d.warning);}
      // ok with a warning is the half-success: the credential is on the watch
      // but the radio was not confirmed powered, so it will not join. Saying
      // nothing here is what made the original defect invisible -- the backend
      // logged it and the page reported a plain success.
      else{toast('WiFi set up to '+ssid+(d.service?' ('+d.service+')':''));}
      setTimeout(ctlFetch,2500);
    }).catch(()=>{ctlPending.delete('net:wifi');ctlFetch();});
}
function ncToggle(tech,on){
  ctlPending.add('net:'+tech); renderControl(ctlCache[ctlSerial]||{});   // pulse until the read reflects it
  setTimeout(()=>{ctlPending.delete('net:'+tech);},2600);
  fetch('/api/watch/'+encodeURIComponent(ctlSerial)+'/toggle/'+tech+'/'+(on?'on':'off'),{method:'POST'})
    .then(()=>setTimeout(ctlFetch,1600)).catch(()=>ctlFetch());
}

// ── Battery tab ─────────────────────────────────────────────────────────────
// There is nothing to *control* about a battery, so this is read-only detail:
// voltage, current, temperature, cycles, health, measured standby drain, and
// the fetched-once history chart at its foot.
function bodyBat(d){
  // Two columns, each led by a gauge value (mo): Battery = the charge story,
  // Status = the electrical readings.
  d=d||{};
  const bv=_num(d.bat_volt),ba=_num(d.bat_curr),bt=_num(d.bat_temp),uv=_num(d.usb_volt);
  const cur=ba==null?null:`${(ba/1000).toFixed(0)} mA ${ba<-5?'\u25bc':ba>5?'\u25b2':''}`;
  const bat=_sec('Battery',
    _kvg('Charge',d.bat_cap!=null&&d.bat_cap!==''?d.bat_cap+'%':null,spark('bcap',0,100,'low'))+
    _kv('Status',d.bat_status)+_kv('Health',d.bat_health)+
    _kv('USB in',uv!=null&&uv>0?(uv/1e6).toFixed(2)+' V':(+d.usb_online?'online':null))+
    _kv('Standby',d.standby_measured!=null?`${d.standby_measured} %/h · ~${fmtDur(85/d.standby_measured)}`:null));
  const stat=_sec('Status',
    _kvg('Temp',bt!=null?(bt/10).toFixed(1)+' °C':null,spark('btemp',15,50,'high'))+
    _kvg('Voltage',bv?(bv/1e6).toFixed(3)+' V':null,spark('bvolt',3.2,4.35,'low'))+
    _kvg('Current',cur,spark('bcur',-600,600,'low'))+
    _kv('Cycles',d.bat_cycles)+_kv('Tech',d.bat_tech));
  const hist=biHist[ctlSerial], histPts=(hist&&hist.points)||[];
  const span=histPts.length>=2?(histPts[histPts.length-1].ts-histPts[0].ts)/86400:0;
  const histSec=histPts.length>=2
    ? `<div class="cc-sec"><div class="cc-sech">Battery history <span class="dim">${span>=1?span.toFixed(0)+'d':'&lt;1d'} of record</span>`
        +(hist.rate?` <span class="dim">&middot; ~${(+hist.rate).toFixed(2)}%/h standby</span>`:'')
        +`</div>${sparkSvg(histPts,hist.marks,true)}<div class="dim" style="font-size:10px">red lines: powered off / worn / data gaps</div></div>`
    : '';
  return `<div class="cc-cols"><div class="cc-col">${bat}</div><div class="cc-col">${stat}</div></div>`
    +histSec+drainHistSec();
}

// Drain-test history for THIS watch (mo: it was missing from the Power page).
let drainHistAll=null;
function drainHistFetch(){
  fetch('/api/drain/history').then(r=>r.json()).then(d=>{
    drainHistAll=d&&d.tests?d.tests:[];
    if(ctlTab==='bat')renderControl(ctlCache[ctlSerial]||{});
  }).catch(()=>{drainHistAll=[];});
}
function drainHistSec(){
  if(drainHistAll===null)return '<div class="cc-sec"><div class="cc-sech">Drain tests</div><span class="dim">loading&hellip;</span></div>';
  const cn=(ctlCache[ctlSerial]&&ctlCache[ctlSerial].geometry&&ctlCache[ctlSerial].geometry.machine)||ctlName;
  const mine=drainHistAll.filter(t=>t.codename===cn).slice(0,8);
  if(!mine.length)return '<div class="cc-sec"><div class="cc-sech">Drain tests</div><span class="dim">none recorded for '+esc(cn||'this watch')+'</span></div>';
  const rows=mine.map(t=>{
    const when=t.start_ts?new Date(t.start_ts*1000).toISOString().slice(0,10):'?';
    const est=t.rate?'~'+fmtDur(85/t.rate):'';
    return '<div class="bc-row"><span class="bc-n">'+when+'</span>'+
      '<span class="dim" style="flex:1">'+ (t.start_pct!=null?t.start_pct+'% &rarr; '+(t.end_pct!=null?t.end_pct+'%':'?'):'')+
      (t.stopped?' <span class="warn">stopped</span>':'')+' &middot; '+(t.samples||0)+' samples</span>'+
      '<span class="bc-t" title="'+esc(est)+'">'+(t.rate!=null?(+t.rate).toFixed(2)+'%/h':'&mdash;')+'</span></div>';});
  return '<div class="cc-sec"><div class="cc-sech">Drain tests</div>'+rows.join('')+'</div>';
}
// ── Settings tab ────────────────────────────────────────────────────────────
// A mirror of the watch's own settings, limited to what the other tabs don't
// already control (mo): the boolean prefs are live toggles that write dconf;
// watchface/launcher/wallpaper show read-only (a fleet manager rarely sets them
// remotely). Fetched on demand like the battery history, cached per serial.
let avData={};   // per-serial {brightness, has_speaker, volume, muted}
function settingsFetch(serial){
  fetch('/api/watch/'+encodeURIComponent(serial)+'/settings').then(r=>r.json()).then(d=>{
    if(ctlSerial!==serial)return;
    ctlSettings[serial]=d;
    ctlPending.clear();   // the fresh state reflects any writes — stop their pulse
    if(ctlTab==='set')renderControl(ctlCache[serial]||{});
  }).catch(()=>{
    if(ctlSerial!==serial)return;
    ctlSettings[serial]={ok:false,error:'unreachable'};
    if(ctlTab==='set')renderControl(ctlCache[serial]||{});
  });
  fetch('/api/watch/'+encodeURIComponent(serial)+'/av').then(r=>r.json()).then(a=>{
    if(ctlSerial!==serial||!a||!a.ok)return;
    avData[serial]=a;
    if(ctlTab==='set')renderControl(ctlCache[serial]||{});
  }).catch(()=>{});
}
function settingsWrite(key,on){
  const s=ctlSerial;
  ctlPending.add('set:'+key); renderControl(ctlCache[s]||{});   // pulse until confirmed
  fetch('/api/watch/'+encodeURIComponent(s)+'/setting/'+(on?'on':'off')+key,{method:'POST'})
    .then(r=>r.json()).then(d=>{if(!d.ok)toastErr('setting write failed');setTimeout(()=>settingsFetch(s),400);})
    .catch(()=>{toastErr('setting write failed');settingsFetch(s);});
}
// Quick-panel toggle mirror: each toggle is an icon in a grey circle, dimmed
// when the toggle is disabled in the watch's quick panel and full when enabled;
// a click flips it (the backend rewrites the whole dconf dict). Icons are the
// watch's own ios-* art (asteroid-icons-ion, 512-grid fill paths, the clean
// filled sibling where the settings icon was Inkscape-messy); tooltips carry
// the toggle name (mo).
const QPICONS={
 lockButton:'<path d="M256 304c-8.822 0-16 7.178-16 16s7.178 16 16 16 16-7.178 16-16-7.178-16-16-16z"/><path d="M168 224v-72c0-48.523 39.484-88 88.016-88C304.531 64 344 103.477 344 152v8h16v-8c0-57.43-46.562-104-103.984-104C198.562 48 152 94.57 152 152v72H96v240h320V224H168zm96 126.992V384h-16v-33.008c-13.802-3.553-24-16.082-24-30.992 0-17.673 14.327-32 32-32s32 14.327 32 32c0 14.91-10.198 27.439-24 30.992z"/>',
 settingsButton:'<path d="M411.1 256c0-23.9 14.8-42.8 36.9-55.8-4-13.3-9.3-26.2-15.8-38.2-24.9 6.5-45-3.2-62-20.2-16.9-16.9-22.1-37.1-15.6-62-12-6.5-24.8-11.8-38.2-15.8-13 22.2-36.4 36.9-60.4 36.9-23.9 0-47.4-14.7-60.4-36.9-13.4 4-26.2 9.3-38.2 15.8 6.5 24.9 1.3 45-15.6 62-16.9 16.9-37.1 26.7-61.9 20.2-6.6 12-11.9 24.8-15.9 38.2 22.2 13 37 31.9 37 55.8s-14.8 47.4-37 60.4c4 13.4 9.3 26.2 15.8 38.2 24.9-6.5 45-1.3 61.9 15.6 17 16.9 22.1 37.1 15.6 62 12.1 6.5 24.8 11.8 38.2 15.8 13-22.2 36.5-36.9 60.4-36.9s47.4 14.7 60.4 36.9c13.4-4 26.2-9.3 38.2-15.8-6.5-24.9-1.3-45 15.6-62 16.9-16.9 37.1-26.7 62-20.2 6.5-12.1 11.8-24.9 15.8-38.2-22.1-13-36.8-31.9-36.8-55.8zM256 352c-52.9 0-96-43-96-96s43-96 96-96 96 43 96 96-43 96-96 96z"/>',
 brightnessToggle:'<path d="M248 400h16v64h-16zm0-352h16v64h-16zM48 248h64v16H48zm352 0h64v16h-64zM148.452 352.163l11.313 11.314-45.254 45.254-11.314-11.313zM397.49 103.262l11.313 11.313-45.255 45.255-11.313-11.314zM159.905 148.52l-11.314 11.313-45.254-45.254 11.313-11.314zM408.67 397.421l-11.313 11.314-45.255-45.255 11.314-11.313zM256 160c-52.9 0-96 43.1-96 96s43.1 96 96 96 96-43.1 96-96-43.1-96-96-96z"/>',
 bluetoothToggle:'<path d="m286 256 98-87L255.8 32H240v180l-89.4-77-22.6 25 112 96-112 96 22.6 25.8L240 299v181h15.8l.2-.4L384 344l-98-88zm51.8 88.5L272 415V287.2l65.8 57.3zM272 225.6V97.1l65.8 71.2-65.8 57.3z"/>',
 hapticsToggle:'<path d="M364.172 293.613c11.988-34.529 6.316-70.638-11.91-98.966l14.166-82.325L258.106 74.71l-39.9 73.389c-31.861 10.937-58.691 35.76-70.68 70.289-11.988 34.525-6.315 70.633 11.911 98.965l-14.167 82.324 108.322 37.613 39.9-73.391c31.862-10.938 58.692-35.76 70.68-70.286zm-189.565-65.821c15.515-44.685 64.771-68.547 109.452-53.034 44.68 15.515 68.548 64.768 53.031 109.453-15.514 44.68-64.77 68.547-109.45 53.031-44.68-15.513-68.547-64.771-53.033-109.45z"/>',
 wifiToggle:'<path d="M256 112c72.3 0 146.5 29.1 201.4 78.4L442 206.7c-22.9-20.4-48.7-36.8-77-48.7-34.5-14.6-71.2-22-109-22s-74.5 7.4-109 22c-28.3 12-54.1 28.3-77 48.7l-15.4-16.3C109.5 141.1 183.7 112 256 112m0-16c-83 0-166.1 35.8-224 93.7l37.3 39.6c24.3-24.3 52.5-43.3 83.9-56.6C185.8 159 220.3 152 256 152s70.2 7 102.7 20.7c31.4 13.3 59.7 32.3 83.9 56.6l37.3-39.6C422.1 131.8 339 96 256 96z"/><path d="M256 225c45.6 0 88.9 15.9 123.4 44.9l-17 17c-29.9-24.6-67.2-38-106.4-38s-76.5 13.4-106.4 38l-17-17c34.5-29 77.8-44.9 123.4-44.9m0-16c-57.2 0-109 23.1-146.6 60.4L149 309c28.7-28.4 66.6-44 107-44 40.4 0 78.3 15.6 107 44l39.6-39.6C365 232.1 313.2 209 256 209zm0 128c15.4 0 29.9 5.4 41.3 15.1L256 393.4l-41.3-41.3c11.4-9.7 25.9-15.1 41.3-15.1m0-16c-25.9 0-48.9 12.3-63.6 31.4L256 416l63.6-63.6C304.9 333.3 281.9 321 256 321z"/>',
 soundToggle:'<path d="m374.1 128-13.6 10.3C384.6 171.2 399 211.9 399 256c0 44.1-14.4 84.8-38.6 117.7L374 384c26.3-35.7 41.9-80 41.9-128s-15.5-92.3-41.8-128zM320 351.8c20-26.8 32-59.9 32-95.8s-12-69-32-95.8l-13.6 10.1c17.9 24 28.6 53.6 28.6 85.7s-10.7 61.7-28.6 85.7l13.6 10.1zm-46.9-31.9C286.8 302 295 280 295 256s-8.2-46-21.9-63.9l-13.5 9.8c11.6 15.1 18.5 33.8 18.5 54.1s-6.9 38.9-18.5 54.1l13.5 9.8zM153.9 216H96v80h57.9l70.1 56V160z"/>',
 cinemaToggle:'<path d="M56 88v336h400V88H56zm72 320H72v-48h56v48zm0-64H72v-48h56v48zm0-64H72v-48h56v48zm0-64H72v-48h56v48zm0-64H72v-48h56v48zm240 256H144V264h224v144zm0-160H144V104h224v144zm72 160h-56v-48h56v48zm0-64h-56v-48h56v48zm0-64h-56v-48h56v48zm0-64h-56v-48h56v48zm0-64h-56v-48h56v48z"/>',
 aodToggle:'<path d="M337.254 336.707c25.746-25.944 36.253-60.953 32.076-94.378l48.387-68.094-81.39-80.772-67.722 48.905c-33.457-3.923-68.385 6.85-94.131 32.794-25.745 25.941-36.25 60.95-32.075 94.378l-48.387 68.093 81.389 80.772 67.723-48.906c33.458 3.922 68.385-6.85 94.13-32.792z"/><path d="M61.547 248a8 8 0 0 0-8 8 8 8 0 0 0 8 8h53.86a8 8 0 0 0 8-8 8 8 0 0 0-8-8zm335.047 0a8 8 0 0 0-8 8 8 8 0 0 0 8 8h53.86a8 8 0 0 0 8-8 8 8 0 0 0-8-8zM256 388.594a8 8 0 0 0-8 8v53.86a8 8 0 0 0 8 8 8 8 0 0 0 8-8v-53.86a8 8 0 0 0-8-8m0-335.047a8 8 0 0 0-8 8v53.86a8 8 0 0 0 8 8 8 8 0 0 0 8-8v-53.86a8 8 0 0 0-8-8m99.416 293.869a8 8 0 0 0-5.658 2.342 8 8 0 0 0 0 11.314l38.086 38.084a8 8 0 0 0 11.312 0 8 8 0 0 0 0-11.312l-38.084-38.086a8 8 0 0 0-5.656-2.342M118.5 110.5a8 8 0 0 0-5.656 2.344 8 8 0 0 0 0 11.312l38.084 38.086a8 8 0 0 0 11.314 0 8 8 0 0 0 0-11.314l-38.086-38.084a8 8 0 0 0-5.656-2.344"/>',
 powerOffToggle:'<path d="M390.7 99.7c-2.8-2.4-6.4-3.7-10.2-3.7-4.6 0-9 2-11.9 5.5-2.7 3.2-4 7.2-3.7 11.4.3 4.2 2.3 8 5.5 10.7 39.5 33.5 62.2 82.1 62.2 133.3 0 96.9-79.2 175.8-176.6 175.8S79.4 353.8 79.4 256.9c0-51.3 22.7-99.9 62.2-133.3 3.2-2.7 5.2-6.5 5.5-10.7.3-4.2-1-8.2-3.7-11.4-3-3.5-7.3-5.5-11.9-5.5-3.7 0-7.3 1.3-10.2 3.7C74.7 139.1 48 196.4 48 256.9 48 371.1 141.3 464 256 464s208-92.9 208-207.1c0-60.5-26.7-117.8-73.3-157.2z"/><path d="M257 272c8.8 0 16-7.2 16-16V64c0-8.8-7.2-16-16-16s-16 7.2-16 16v192c0 8.8 7.2 16 16 16z"/>',
 rebootToggle:'<path d="M256 384.1c-70.7 0-128-57.3-128-128.1s57.3-128.1 128-128.1V84l96 64-96 55.7v-55.8c-59.6 0-108.1 48.5-108.1 108.1 0 59.6 48.5 108.1 108.1 108.1S364.1 316 364.1 256H384c0 71-57.3 128.1-128 128.1z"/>',
 musicButton:'<path d="M406.3 48.2c-4.7.9-202 39.2-206.2 40-4.2.8-8.1 3.6-8.1 8v240.1c0 1.6-.1 7.2-2.4 11.7-3.1 5.9-8.5 10.2-16.1 12.7-3.3 1.1-7.8 2.1-13.1 3.3-24.1 5.4-64.4 14.6-64.4 51.8 0 31.1 22.4 45.1 41.7 47.5 2.1.3 4.5.7 7.1.7 6.7 0 24-1.3 39.2-11.2 11-7.2 24.1-21.4 24.1-47.8V186l192-39v140.7c0 4.1-.2 8.9-2.5 13.4-3.1 5.9-8.5 10.2-16.2 12.7-3.3 1.1-7.8 2.1-13.1 3.3-24.1 5.4-64.4 14.5-64.4 51.7 0 33.7 26.3 45.6 41.8 47.3 1.2.1 2.6.1 4.1.1 10.2 0 25.7-2.5 38.8-10 17.9-10.3 27.5-26.8 27.5-48.2V55.9c-.1-4.4-3.8-8.9-9.8-7.7zM192 404.8c0 15.5-5.6 27.3-16.8 34.6-11.9 7.8-26.3 8.7-30.5 8.7-1.9 0-3.6-.4-5.1-.6-2.3-.3-10.5-1.9-17.3-7.4-6.9-5.5-10.4-13.7-10.4-24.2 0-22.6 24.6-30 51.9-36.2 5.7-1.3 10.6-2.4 14.6-3.7 5.5-1.8 9.5-4.2 13.5-6.9v35.7zm208-47c0 15.5-6.6 26.9-19.4 34.3-10.4 5.9-23.1 7.9-30.9 7.9-1.3 0-2.1.1-2.4 0-4.6-.5-27.6-4.2-27.6-31.2 0-22.6 24.6-30 51.9-36.2 5.7-1.3 10.7-2.4 14.7-3.7 5.5-1.8 9.6-4.2 13.6-6.9v35.8zm0-226.9-192 38v-66l192-37.2v65.2z"/>',
 flashlightButton:'<path d="M400 188.8C400 110.9 333.9 48 256 48s-144 62.9-144 140.8c0 31.1 13.2 59.1 30.2 83.1h-.3c10.9 15 21.4 27.7 31.5 45 22 37.8 18.6 74.3 18.7 81.5v1.5h128v-1.5c0-8.9-3.6-43.7 18.4-81.5 10.1-17.3 20.6-30 31.5-45h-.1c16.9-23.9 30.1-52 30.1-83.1zm-49 81.5c-.6.8-1.1 1.5-1.7 2.3-8.1 10.9-16.5 22.2-24.7 36.2-17.3 29.7-20.4 58.2-20.8 75.2H288V271.9l32-63.9h-16.6L272 271.9V384h-32V271.9L208.6 208H192l32 63.9V384h-15.9c-.5-17-3.9-45.7-20.9-75-4.5-7.7-9.1-15-13.7-21h.2l-18.6-25.6c-15.8-21.6-27.1-47.1-27.1-73.6 0-33.4 16-64.9 39.6-88.5 23.6-23.6 55-36.5 88.4-36.5s64.8 12.8 88.4 36.4c23.6 23.6 39.6 55 39.6 88.4 0 26.5-11.3 51.9-27.1 73.6l-5.9 8.1zM224 448h64v16h-64zm-16-32h96v16h-96z"/>'
};
function bodyQuickpanel(qp){
  if(!qp||!qp.length)return '';
  const btns=qp.map(t=>`<button class="qpb${t.enabled?' on':''}${ctlPending.has('qp:'+t.id)?' cmd-pending':''}" title="${esc(t.label)}" onclick="quickpanelSet('${t.id}',${t.enabled?0:1})"><svg class="qpi" viewBox="0 0 512 512">${QPICONS[t.id]||''}</svg></button>`).join('');
  return `<div class="cc-sec"><div class="cc-sech">Quick panel</div><div class="qp">${btns}</div></div>`;
}
function quickpanelSet(id,on){
  const s=ctlSerial;
  ctlPending.add('qp:'+id); renderControl(ctlCache[s]||{});   // pulse until confirmed
  fetch('/api/watch/'+encodeURIComponent(s)+'/quickpanel/'+id+'/'+(on?'on':'off'),{method:'POST'})
    .then(r=>r.json()).then(d=>{if(!d.ok)toastErr('quickpanel write failed');setTimeout(()=>settingsFetch(s),400);})
    .catch(()=>{toastErr('quickpanel write failed');settingsFetch(s);});
}
// ── Clock (arbitrary time) — the top of the Settings tab ────────────────────
// Spinners for hour/min and day/month/year, each reacting to the mouse wheel
// and to its ▲▼, matching the watch's own spinner UI. The dialled value lives
// in ctlDate so a 3s poll re-render can't reset it mid-adjust. Set clock applies
// it; Sync from host (moved here from the System tab) resets it to the host.
function _dateNow(){const t=new Date();return {y:t.getFullYear(),mo:t.getMonth()+1,d:t.getDate(),h:t.getHours(),mi:t.getMinutes()};}
function _daysInMonth(y,mo){return new Date(y,mo,0).getDate();}
function ctlDateAdj(f,delta){
  const D=ctlDate; if(!D)return;
  ctlDateTouched=true;                     // the user is dialing — stop tracking now
  if(f==='h')D.h=(D.h+delta+24)%24;
  else if(f==='mi')D.mi=(D.mi+delta+60)%60;
  else if(f==='mo')D.mo=(D.mo+delta+11)%12+1;
  else if(f==='y')D.y=Math.min(2099,Math.max(1970,D.y+delta));
  else if(f==='d'){const dim=_daysInMonth(D.y,D.mo);D.d=(D.d-1+delta+dim)%dim+1;}
  const dim=_daysInMonth(D.y,D.mo); if(D.d>dim)D.d=dim;   // clamp after a shorter month
  renderControl(ctlCache[ctlSerial]||{});
}
function ctlDateWheel(e,f){e.preventDefault();ctlDateAdj(f,e.deltaY<0?1:-1);}
function ctlDateApply(){
  const s=ctlSerial,z=n=>String(n).padStart(2,'0'),D=ctlDate;
  const when=`${D.y}-${z(D.mo)}-${z(D.d)} ${z(D.h)}:${z(D.mi)}:00`;
  fetch('/api/watch/'+encodeURIComponent(s)+'/datetime/'+encodeURIComponent(when),{method:'POST'})
    .then(r=>r.json()).then(d=>toastRes(d.ok, 'clock set: '+when, 'set clock failed'))
    .catch(()=>toastErr('set clock failed'));
}
function bodyClock(d){
  // Track the live clock until the user dials a spinner, then hold their pick —
  // so the preselected time is "now" by default and freezes only once grabbed.
  if(ctlDate===null||!ctlDateTouched)ctlDate=_dateNow();
  const z=n=>String(n).padStart(2,'0'), D=ctlDate;
  const spin=(f,val,lbl)=>`<div class="spin" onwheel="ctlDateWheel(event,'${f}')" title="scroll or use the arrows to change the ${lbl}">`+
    `<button class="spin-b" tabindex="-1" onclick="ctlDateAdj('${f}',1)">&#9650;</button>`+
    `<div class="spin-v">${val}</div>`+
    `<button class="spin-b" tabindex="-1" onclick="ctlDateAdj('${f}',-1)">&#9660;</button>`+
    `<div class="spin-l">${lbl}</div></div>`;
  const spins=spin('h',z(D.h),'hr')+spin('mi',z(D.mi),'min')+`<div class="spin-sep"></div>`+
    spin('d',z(D.d),'day')+spin('mo',z(D.mo),'mon')+spin('y',D.y,'year');
  return `<div class="cc-sec"><div class="cc-sech">Clock</div>`+
    `<div class="spins">${spins}</div>`+
    `<div class="cc-tgls">`+
      `<button class="cc-act mini" onclick="ctlDateApply()" title="set the watch clock to the dialled time">Set clock</button>`+
      `<button class="cc-act mini" id="cc-time" onclick="ccSyncTime()" title="reset the watch clock + timezone to the host">Sync from host</button>`+
    `</div></div>`;
}
// Settings: every sub-topic collapsible (all may be open at once), only the
// Clock open by default (mo). .clps-inner CSS suppresses the wrapped
// builders' own headers so the collapsible header is the only one.
function _wrapInner(h){return '<div class="clps-inner">'+h+'</div>';}
function setGroup(name){
  const st=ctlSettings[ctlSerial];
  if(!st)return '<span class="dim">loading&hellip;</span>';
  if(!st.ok)return '<span class="err">'+esc(st.error||'unreachable')+'</span>';
  const rows=(st.settings||[]).filter(r=>r.group===name);
  const items=rows.map(r=>{
    if(r.type==='bool'){
      const on=!!r.value, def=r.is_set?'':' <span class="dim">(default)</span>';
      return `<div class="cc-k">${esc(r.label)}${def}</div><div class="cc-v">`+
        `<button class="cc-tgl set-tgl${on?' on':''}${ctlPending.has('set:'+r.key)?' cmd-pending':''}" onclick="settingsWrite('${r.key}',${on?0:1})">${on?'ON':'OFF'}</button></div>`;
    }
    const v=r.value?String(r.value):'', base=v?v.split('/').pop():'\u2014';
    return `<div class="cc-k">${esc(r.label)}</div><div class="cc-v"><span title="${esc(v)}">${esc(base)}</span></div>`;
  }).join('');
  return items?'<div class="cc-grid">'+items+'</div>':'<span class="dim">nothing here</span>';
}
function avRows(kind){
  const av=avData[ctlSerial]; if(!av)return '<span class="dim">loading&hellip;</span>';
  const snap=(v,d)=>v!=null?Math.round(v/10)*10:d;
  const slider=(val,min,fn)=>`<input type="range" class="av-range" min="${min}" max="100" step="10" value="${val}" `+
    `oninput="this.nextElementSibling.textContent=this.value+'%'" onchange="${fn}(this.value)">`+
    `<span class="av-val">${val}%</span>`;
  let items='';
  if(kind==='display'){
    items=`<div class="cc-k">Brightness</div><div class="cc-v av-sl">${slider(snap(av.brightness,50),10,'avBright')}</div>`;
  }else{
    if(av.has_speaker){
      items+=`<div class="cc-k">Volume</div><div class="cc-v av-sl">${slider(snap(av.volume,50),0,'avVol')}</div>`;
      const m=!!av.muted;
      items+=`<div class="cc-k">Mute</div><div class="cc-v">`+
        `<button class="cc-tgl set-tgl${m?' on':''}${ctlPending.has('av:mute')?' cmd-pending':''}" onclick="avMute(${m?0:1})">${m?'ON':'OFF'}</button></div>`;
    }
    if(av.has_mic){
      items+=`<div class="cc-k">Microphone</div><div class="cc-v av-mic" id="av-mic">`+
        `<button class="cc-act mini" onclick="avRecord()" title="record 5s of mic audio, then play it back / download">Record 5s</button></div>`;
    }
    if(!items)items='<div class="cc-k dim">no speaker or mic</div><div class="cc-v"></div>';
  }
  return '<div class="cc-grid">'+items+'</div>';
}
function wakeRows(){
  // MCE wake gestures in the watch's own vocabulary — the doubletap policy is
  // a tri-state, not a boolean, so it renders as its three states verbatim.
  const st=ctlSettings[ctlSerial], mce=(st&&st.mce)||{};
  const pick=(kind,cur,vals)=>vals.map(v=>
    `<button class="cc-act mini${cur===v?' on':''}${ctlPending.has('wake:'+kind+v)?' cmd-pending':''}" onclick="wakeSet('${kind}','${v}')">${v}</button>`).join(' ');
  return '<div class="cc-grid">'+
    '<div class="cc-k">Tap to wake</div><div class="cc-v">'+pick('tap',mce.doubletap,['never','always','proximity'])+'</div>'+
    '<div class="cc-k">Tilt to wake</div><div class="cc-v">'+pick('tilt',mce.wrist,['enabled','disabled'])+'</div></div>';
}
function wakeSet(kind,value){
  const s=ctlSerial;
  ctlPending.add('wake:'+kind+value);renderControl(ctlCache[s]||{});
  fetch('/api/watch/'+encodeURIComponent(s)+'/wake/'+kind+'/'+value,{method:'POST'})
    .then(r=>r.json()).then(d=>{if(!d.ok)toastErr('wake setting failed'+(d.error?': '+d.error:''));setTimeout(()=>settingsFetch(s),400);})
    .catch(()=>{toastErr('wake setting failed');settingsFetch(s);});
}
function langRows(){
  // System locale via localectl (what the watch itself reports; the settings
  // app drives the same localed). The picker only ever offers locales the
  // WATCH lists, so nothing foreign can be set.
  const st=ctlSettings[ctlSerial], L=(st&&st.locale)||{};
  if(!L.available)return '<span class="dim">no locale data</span>';
  if(!L.available.length)return '<div class="cc-grid"><div class="cc-k">System locale</div><div class="cc-v">'+esc(L.current||'—')+'</div></div>';
  const opts=L.available.map(l=>`<button class="cc-act mini${L.current===l?' on':''}${ctlPending.has('loc:'+l)?' cmd-pending':''}" onclick="localeSet('${jsq(l)}')">${esc(l)}</button>`).join(' ');
  return '<div class="cc-grid"><div class="cc-k">System locale</div><div class="cc-v">'+esc(L.current||'—')+'</div>'+
         '<div class="cc-k">Available</div><div class="cc-v" style="flex-wrap:wrap;justify-content:flex-end">'+opts+'</div></div>';
}
function localeSet(loc){
  const s=ctlSerial;
  ctlPending.add('loc:'+loc);renderControl(ctlCache[s]||{});
  fetch('/api/watch/'+encodeURIComponent(s)+'/locale/'+encodeURIComponent(loc),{method:'POST'})
    .then(r=>r.json()).then(d=>{if(!d.ok)toastErr('locale set failed'+(d.error?': '+d.error:''));setTimeout(()=>settingsFetch(s),600);})
    .catch(()=>{toastErr('locale set failed');settingsFetch(s);});
}
function usbModeRows(d){
  // Doubled from Radios (mo): users coming from the on-watch settings app may
  // expect the USB mode here. Same switch, same handlers.
  const mode=ctlMode||(d&&d.transport)||'adb', isSsh=mode==='ssh';
  const btn=isSsh
    ? `<button class="cc-tgl" onclick="switchAdb('${jsq((d&&d.serial)||ctlSerial)}')" title="switch this watch's USB gadget back to ADB">USB &#8594; ADB</button>`
    : `<button class="cc-tgl" onclick="switchSsh('${jsq((d&&d.serial)||ctlSerial)}')" title="switch this watch's USB gadget to SSH/developer mode">USB &#8594; SSH</button>`;
  return '<div class="cc-grid"><div class="cc-k">Mode</div><div class="cc-v">'+(isSsh?'SSH (developer)':'ADB')+'</div>'+
         '<div class="cc-k">Switch</div><div class="cc-v">'+btn+'</div></div>';
}
function bodySet(d){
  // Section order mirrors the on-watch settings app (mo), so muscle memory
  // carries over: Display, Nightstand, Quick panel, Wallpaper & Watchface,
  // Sound, Time & Date (the one open by default), Units, USB mode, Weather.
  return _clps('set-display','Display',avRows('display')+setGroup('Display')+wakeRows())
    +_clps('set-nightstand','Nightstand',setGroup('Nightstand'))
    +_clps('set-quickpanel','Quick panel',_wrapInner(bodyQuickpanel((ctlSettings[ctlSerial]||{}).quickpanel)))
    +_clps('set-appearance','Wallpaper &amp; Watchface',setGroup('Appearance'))
    +_clps('set-sound','Sound',avRows('sound'))
    +_clps('set-clock','Time &amp; Date',_wrapInner(bodyClock(d)))
    +_clps('set-language','Language',langRows())
    +_clps('set-units','Units',setGroup('Units'))
    +_clps('set-usb','USB mode',usbModeRows(d))
    +_clps('set-weather','Weather',_wrapInner(bodyWeather()));
}

function avRecord(){
  const box=document.getElementById('av-mic'), s=ctlSerial; if(!box)return;
  box.innerHTML='<span class="dim">recording 5s&hellip;</span>';
  fetch('/api/watch/'+encodeURIComponent(s)+'/record/5',{method:'POST'}).then(r=>r.json()).then(d=>{
    if(document.getElementById('av-mic')!==box)return;
    if(d&&d.ok){
      const u='/api/watch/'+encodeURIComponent(s)+'/recording.wav?t='+Date.now();
      box.innerHTML='<audio controls src="'+u+'" style="height:30px;max-width:190px;vertical-align:middle"></audio>'+
        '<a class="cc-act mini" href="'+u+'" download="'+esc(s)+'.wav">download</a>'+
        '<button class="cc-act mini" onclick="avRecord()">re-record</button>';
    }else{
      box.innerHTML='<span class="err">record failed</span> <button class="cc-act mini" onclick="avRecord()">retry</button>';
      toastErr('record failed'+(d&&d.error?': '+d.error:''));
    }
  }).catch(()=>{box.innerHTML='<span class="err">record failed</span> <button class="cc-act mini" onclick="avRecord()">retry</button>';});
}
function _avPost(path,fn){
  const s=ctlSerial;
  fetch('/api/watch/'+encodeURIComponent(s)+'/'+path,{method:'POST'})
    .then(r=>r.json()).then(fn).catch(()=>toastErr('failed'));
}
function avBright(v){_avPost('brightness/'+v,d=>{if(avData[ctlSerial])avData[ctlSerial].brightness=+v;if(!d||!d.ok)toastErr('brightness failed');});}
function avVol(v){_avPost('volume/'+v,d=>{if(avData[ctlSerial])avData[ctlSerial].volume=+v;if(!d||!d.ok)toastErr('volume failed');});}
function avMute(on){
  ctlPending.add('av:mute'); renderControl(ctlCache[ctlSerial]||{});
  _avPost('mute/'+(on?'on':'off'),d=>{ctlPending.delete('av:mute');
    if(d&&d.ok&&avData[ctlSerial])avData[ctlSerial].muted=!!on; else toastErr('mute failed');
    renderControl(ctlCache[ctlSerial]||{});});
}
function closeControl(){const cc=document.getElementById('cc');cc.style.display='none';ctlSerial=null;if(ctlPoll){clearTimeout(ctlPoll);ctlPoll=null;}}
// ── Row action floating menus ───────────────────────────────────────────────
let _menuAnchor=null;
function openMenu(ev,html){
  ev.stopPropagation();
  _menuAnchor=ev.currentTarget.getBoundingClientRect();
  document.getElementById('menu').innerHTML=html;
  placeMenu();
}
// Position the menu against its anchor, flipping above/below and clamping to
// the viewport. Kept separate from openMenu so async content (the sparkline,
// which loads after the box opens) can re-place once its real size is known.
function placeMenu(){
  const m=document.getElementById('menu'); if(!_menuAnchor)return;
  m.style.left='-9999px'; m.style.top='0px'; m.style.display='block';
  const r=_menuAnchor, mw=m.offsetWidth, mh=m.offsetHeight;
  let left=r.left, top=r.bottom+3;
  if(left+mw>window.innerWidth-8)left=window.innerWidth-8-mw;
  if(top+mh>window.innerHeight-8)top=Math.max(8,r.top-mh-3);
  m.style.left=Math.max(8,left)+'px'; m.style.top=top+'px';
}
function closeMenu(){document.getElementById('menu').style.display='none';}
// ── Transparent-screen cutout detection ─────────────────────────────────────
// A product PNG whose screen is cut to transparent alpha lets us composite the
// live screenshot behind it (bezel + hands occlude). We only need the bounding
// box of the ENCLOSED transparent region: flood-fill transparency inward from
// the border (that is the render's transparent background) and take whatever
// transparency is left — the screen hole. Robust to the hole being split by
// opaque foreground (narwhal's hands): we union all interior-transparent px.
function holeBoxFromAlpha(alpha,w,h,thr){
  thr=thr||128;
  const isT=i=>alpha[i]<thr;
  const bg=new Uint8Array(w*h), stack=[];
  const seed=(x,y)=>{if(x<0||x>=w||y<0||y>=h)return;const i=y*w+x;if(!bg[i]&&isT(i)){bg[i]=1;stack.push(i);}};
  for(let x=0;x<w;x++){seed(x,0);seed(x,h-1);}
  for(let y=0;y<h;y++){seed(0,y);seed(w-1,y);}
  while(stack.length){const i=stack.pop(),x=i%w,y=(i/w)|0;seed(x-1,y);seed(x+1,y);seed(x,y-1);seed(x,y+1);}
  let x0=w,y0=h,x1=-1,y1=-1;
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){const i=y*w+x;if(isT(i)&&!bg[i]){if(x<x0)x0=x;if(x>x1)x1=x;if(y<y0)y0=y;if(y>y1)y1=y;}}
  if(x1<0)return null;
  return {x:x0/w,y:y0/h,w:(x1-x0+1)/w,h:(y1-y0+1)/h};
}
function detectHole(img){
  const w=img.naturalWidth,h=img.naturalHeight;
  if(!w||!h)return null;
  const c=document.createElement('canvas');c.width=w;c.height=h;
  const ctx=c.getContext('2d');ctx.drawImage(img,0,0);
  let d;try{d=ctx.getImageData(0,0,w,h).data;}catch(e){return null;}  // taint guard (same-origin, shouldn't fire)
  const a=new Uint8Array(w*h);
  for(let i=0;i<w*h;i++)a[i]=d[i*4+3];
  return holeBoxFromAlpha(a,w,h);
}
const _holeCache={};
function holeFor(codename,img){
  if(codename in _holeCache)return _holeCache[codename];
  return (_holeCache[codename]=detectHole(img));
}
function openWatchImg(codename,serial,ev,isRound,res){
  if(ev){ev.stopPropagation();wimgAX=ev.clientX;wimgAY=ev.clientY;}
  _wimgMoved=false;   // a fresh open re-anchors to the click, like the Control Center
  // Load the product photo in a device frame; onProdLoad then decides the
  // layout once we can inspect the image for a transparent screen cutout.
  const o=document.getElementById('wimg');
  o.innerHTML=
    `<div class="wimg-hd" onmousedown="wimgDragStart(event)"><span>${esc(codename)}</span><span class="wimg-x" onclick="closeWatchImg()">&times;</span></div>`+
    `<div class="wimg-body" id="wimg-body">`+
      `<div class="device" id="device"><div class="dev-frame" id="devframe">`+
        `<img class="dev-prod" id="prodimg" alt="" draggable="false" onerror="closeWatchImg()" `+
          `onload="onProdLoad('${esc(codename)}','${esc(serial||'')}',${isRound?1:0},'${res?esc(res):''}')" `+
          `src="/api/watch-image/${encodeURIComponent(codename)}"></div></div>`+
    `</div>`+
    // Screenshot actions live HERE, where the screenshot already is. They were
    // in the row menu, three surfaces away from the picture they act on.
    (serial?`<div class="wimg-acts">`+
      `<button class="btn" onclick="shotRefresh('${jsq(serial)}','${res?esc(res):''}')" title="grab a fresh screenshot from the watch">Update screenshot</button>`+
      `<button class="btn" onclick="shotDownload('${jsq(serial)}','${esc(codename)}')" title="save this screenshot to disk">Download</button>`+
      `</div>`:'')+
    `<div class="wimg-ctl" id="wimghands"></div>`;
  o.style.display='block';
  wimgPlace();
}
function onProdLoad(codename,serial,isRound,res){
  const prod=document.getElementById('prodimg'); if(!prod)return;
  const dev=document.getElementById('device'), frame=document.getElementById('devframe');
  const box=holeFor(codename,prod);
  if(box){
    // Cutout present → composite: the product's transparent screen reveals the
    // screenshot behind it (bezel + hands occlude); a black fill under that so
    // an off / not-yet-loaded screen reads as an off panel. Positions are % of
    // the frame, which is exactly the image (caption lives outside it).
    dev.classList.add('cut');
    // Remember what sizeComposite() needs so it can re-fit on window resize.
    const nw=parseInt((res||'').split('x')[0],10);
    _compo=(nw&&box.w>0)?{boxW:box.w,target:nw*2/3,aspect:prod.naturalWidth/prod.naturalHeight}:null;
    const pct=v=>(v*100).toFixed(3)+'%';
    // Round screens: clip the fill+screenshot to a circle so the square hole
    // bounding box can't shine black corners past the bezel.
    const clip=isRound?';border-radius:50%':'';
    const css=`left:${pct(box.x)};top:${pct(box.y)};width:${pct(box.w)};height:${pct(box.h)}${clip}`;
    const fill=document.createElement('div'); fill.className='dev-fill'; fill.style.cssText=css;
    frame.insertBefore(fill,prod);
    if(serial){
      const shot=document.createElement('img'); shot.className='dev-shot'; shot.id='shotimg';
      shot.style.cssText=css; frame.insertBefore(shot,prod);
      // Physical-hands overlay (narwhal): angled rectangles over the screen,
      // revealed through the product's transparent face like the screenshot.
      const hands=document.createElement('div'); hands.className='dev-hands'; hands.id='devhands';
      hands.style.cssText=css; frame.insertBefore(hands,prod);
      loadHands(serial,codename);
    }
    const cap=document.createElement('div'); cap.className='wimg-cap'; cap.id='shotcap';
    cap.textContent=serial?'loading…':('screen off'+(res?' · '+res:''));
    dev.appendChild(cap);
    if(serial)loadShot(serial,res);
    sizeComposite();
  }else{
    // No cutout yet → product beside a shape-masked screenshot (prior look).
    const cap=document.createElement('div'); cap.className='wimg-cap'; cap.textContent='product';
    dev.appendChild(cap);
    if(serial){
      const sb=document.createElement('div'); sb.id='shotbox';
      sb.innerHTML=`<img class="wimg-shot ${isRound?'shape-round':'shape-rect'}" id="shotimg" alt="" onload="wimgPlace()"><div class="wimg-cap" id="shotcap">loading&hellip;</div>`;
      document.getElementById('wimg-body').appendChild(sb);
      loadShot(serial,res);
    }
  }
  wimgPlace();
}
// narwhal (hands watch): draw where the physical hands point AND offer a control
// to move them. `position` is two values tracking roughly hour:minute (value%60*6
// ≈ degrees — a first-cut mapping to confirm with dodo). The movement is set by
// writing a datetime to /sys/devices/sop716/time (dodoradio's hands-timesync
// convention), so Sync-to-now corrects drift and the dial poses a time. All a
// silent no-op on a watch with no movement.
// ── narwhal hands: mode-based control (Time / Free / Calibrate) ──────────────
// The hands are driven by motor_move_all "minute:hour", each 0..179 = an absolute
// angle at 180 steps/turn (2 deg/step). A hand-drag is ambiguous, so a MODE says
// what it means: Time = read-only clock; Free = drag drives the real hand; the
// motor-zero offset (cal) maps a clock angle to a motor value. Hand art 80% of
// the frame (mo eyeballed 100% as ~20% too big).
const HANDS_SIZE=80;
// Radius of the grab-dot ring, as a % of half the frame — i.e. how far OUTSIDE
// the watch body the dots sit. Eyeball-tunable like HANDS_SIZE.
const HANDS_RING=46;
// Never leave more than this long between position updates while dragging.
// Streaming the drag is not a nicety: a single large jump is resolved by the
// shortest path, so dragging more than half a turn sends the hands the OTHER
// way round (moWerk). Small, frequent steps keep every move under half a turn,
// so the hands track the direction the drag is actually going.
const HANDS_SEND_MS=160;
let _handsSerial=null, _handsCodename=null, _handsDevEl=null, _handsDrag=null;
let _handsBusy=false, _handsPending=false, _handsSent=0;
let handsMode='time';
let handsCal={min_deg:102,hr_deg:108};   // physical degrees at motor value 0, per hand
let handsVal={min:0,hr:0};               // current motor values (0..179)
let handsMatch={min:0,hr:0};             // Calibrate: web angles the user drags onto the real hands
// motor value (0..179, 2 deg/step) <-> clock angle (deg, 12 o'clock = 0)
function valToAngle(v,off){return ((off+v*2)%360+360)%360;}
function angleToVal(a,off){return ((Math.round(((((a-off)%360)+360)%360)/2))%180+180)%180;}
function handsTimeVals(){
  const t=new Date();
  const minA=(t.getMinutes()+t.getSeconds()/60)*6;
  const hrA=((t.getHours()%12)+t.getMinutes()/60)*30;
  return {min:angleToVal(minA,handsCal.min_deg), hr:angleToVal(hrA,handsCal.hr_deg)};
}
function loadHands(serial,codename){
  _handsSerial=serial; if(codename)_handsCodename=codename;
  fetch('/api/watch/'+encodeURIComponent(serial)+'/hands').then(r=>r.json()).then(d=>{
    const hd=d&&d.hands; if(!hd)return;
    if(d.cal)handsCal=d.cal;
    const cn=_handsCodename, frame=document.getElementById('devframe');
    const prod=document.getElementById('prodimg'), el=document.getElementById('devhands');
    if(frame&&prod&&el&&cn){
      // A hands watch: hands-removed base product art, the real hour/minute
      // art ON TOP, centred and rotated about centre.
      //
      // The screenshot layers STAY. The live view is a visual representation
      // of the watch, and on a hands watch the screen is simply the bottom of
      // the stack with the hands above it (moWerk) — black fill, then the
      // screenshot through the base's screen hole, then the physical hands.
      // Removing them showed a dial floating on nothing, and left loadShot
      // with no image to paint, which is what hung the caption on
      // "capturing…" for narwhal alone.
      prod.onload=null;   // swapping src must not re-run the hole composite
      prod.src='/api/watch-hand/'+encodeURIComponent(cn)+'/base';
      frame.appendChild(el);   // lift the hands layer above the product image
      _handsDevEl=el;
      if(handsMode==='time'&&!_handsDrag)handsVal=handsTimeVals();
      _renderHands();
    }
    _renderHandsPanel(hd.position);
  }).catch(()=>{});
}
function _handsDispAngle(which){
  // Calibrate shows where the user is matching (handsMatch); Time/Free show the
  // current motor value mapped through the offset.
  if(handsMode==='calibrate')return handsMatch[which];
  return valToAngle(handsVal[which], which==='hr'?handsCal.hr_deg:handsCal.min_deg);
}
function _renderHands(){
  const el=_handsDevEl, cn=_handsCodename; if(!el||!cn)return;
  const drag=handsMode==='free'||handsMode==='calibrate';
  el.style.cssText='position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;z-index:2';
  // Display only. Dragging happens on the ring dots below — the hand art
  // carries no handler, so nothing here can swallow a grab meant for the other
  // hand the way the minute hand used to.
  const hand=(part,which)=>`<img class="hand-svg" alt="" draggable="false" onerror="this.remove()" `+
    `src="/api/watch-hand/${encodeURIComponent(cn)}/${part}" `+
    `style="position:absolute;left:50%;top:50%;width:${HANDS_SIZE}%;height:${HANDS_SIZE}%;`+
    `transform:translate(-50%,-50%) rotate(${_handsDispAngle(which).toFixed(1)}deg);transform-origin:center center;`+
    `pointer-events:none;touch-action:none">`;
  el.innerHTML=hand('hour','hr')+hand('minute','min');
  _renderHandsRing(drag);
}
// The grab dots. Independent of the hand art on purpose: the minute hand is
// drawn over the hour hand and swallowed every pointer event aimed at it, so
// the hour hand could not be grabbed at all. Each dot rides a ring outside the
// watch at its own hand's angle, so both are always reachable and neither can
// occlude the other.
function _renderHandsRing(drag){
  const frame=document.getElementById('devframe'); if(!frame)return;
  let ring=document.getElementById('handsring');
  if(!drag){ if(ring)ring.remove(); return; }
  if(!ring){
    ring=document.createElement('div'); ring.id='handsring';
    // Above the product image (z2), or the bezel would hide the dots.
    ring.style.cssText='position:absolute;left:0;top:0;width:100%;height:100%;'+
      'pointer-events:none;z-index:3';
    frame.appendChild(ring);
  }
  const dot=(which,label,cls)=>{
    const a=_handsDispAngle(which)*Math.PI/180;      // 0 = 12 o'clock
    const x=50+HANDS_RING*Math.sin(a), y=50-HANDS_RING*Math.cos(a);
    return `<button class="hgrab ${cls}" title="drag to set the ${label} hand" `+
      `onpointerdown="handsDown(event,'${which}')" `+
      `style="left:${x.toFixed(2)}%;top:${y.toFixed(2)}%">${label[0].toUpperCase()}</button>`;
  };
  // The orbit the dots ride. Same percentage geometry as the dots themselves,
  // so the ring and the dots cannot disagree on a non-square frame.
  const orbit=`<div class="horbit" style="left:${50-HANDS_RING}%;top:${50-HANDS_RING}%;`+
    `width:${2*HANDS_RING}%;height:${2*HANDS_RING}%"></div>`;
  ring.innerHTML=orbit+dot('hr','hour','hgrab-hr')+dot('min','minute','hgrab-min');
}
function handsDown(ev,which){
  if(handsMode!=='free'&&handsMode!=='calibrate')return;
  ev.preventDefault(); ev.stopPropagation();
  _handsDrag=which;
  document.addEventListener('pointermove',handsMoveDrag);
  document.addEventListener('pointerup',handsUpDrag);
}
function _handsAngleAt(ev){
  const f=document.getElementById('devframe'); if(!f)return null;
  const r=f.getBoundingClientRect(), cx=r.left+r.width/2, cy=r.top+r.height/2;
  return (Math.atan2(ev.clientY-cy,ev.clientX-cx)*180/Math.PI+90+360)%360;   // 12 o'clock = 0
}
function handsMoveDrag(ev){
  if(!_handsDrag)return;
  const a=_handsAngleAt(ev); if(a===null)return;
  if(handsMode==='calibrate'){
    handsMatch[_handsDrag]=(Math.round(a/2)*2)%360;   // web-only: match the real hand (snap 2 deg)
  }else{
    const off=_handsDrag==='hr'?handsCal.hr_deg:handsCal.min_deg;
    handsVal[_handsDrag]=angleToVal(a,off);           // Free: drive the motor (snap 2 deg)
    // Follow the drag instead of jumping at the end — see HANDS_SEND_MS.
    const now=Date.now();
    if(now-_handsSent>=HANDS_SEND_MS){_handsSent=now; handsCommit();}
  }
  _renderHands();
}
function handsUpDrag(){
  document.removeEventListener('pointermove',handsMoveDrag);
  document.removeEventListener('pointerup',handsUpDrag);
  const wasFree=handsMode==='free';
  if(_handsDrag){_handsDrag=null; if(wasFree)handsCommit();}   // Calibrate drag never moves the motor
}
function handsCommit(){
  if(!_handsSerial)return;
  // One move in flight at a time. A drag produces positions far faster than the
  // watch can be commanded, so overlapping requests would queue up and the
  // hands would keep moving long after the pointer stopped. Coalesce instead:
  // note that another is wanted, and when the current one returns send the
  // values as they are THEN — always the newest, never a backlog of stale ones.
  if(_handsBusy){_handsPending=true;return;}
  _handsBusy=true;
  fetch('/api/watch/'+encodeURIComponent(_handsSerial)+'/hands-move/'+handsVal.min+'/'+handsVal.hr,{method:'POST'})
    .then(r=>r.json()).then(d=>{if(!d||!d.ok)toastErr('hands move failed'+(d&&d.error?' - '+d.error:''));})
    .catch(()=>toastErr('hands move failed'))
    .then(()=>{_handsBusy=false; if(_handsPending){_handsPending=false; handsCommit();}});
}
function handsSetMode(m){
  handsMode=m;
  if(m==='time'&&!_handsDrag)handsVal=handsTimeVals();
  else if(m==='calibrate')handsCalRef();
  _renderHands(); _renderHandsPanel();
}
function handsToTime(){handsVal=handsTimeVals(); _renderHands(); handsCommit(); toast('hands set to current time');}
// Calibrate: command a known spread reference (minute 0, hour 90) so the drag can
// teach the per-hand offset. The web hands start at the ASSUMED position; the user
// drags/nudges them onto the real hands, then Match learns the offset.
function handsCalRef(){
  handsVal={min:0,hr:90};
  handsMatch={min:valToAngle(0,handsCal.min_deg), hr:valToAngle(90,handsCal.hr_deg)};
  handsCommit();
}
function handsCalNudge(which,delta){
  handsMatch[which]=((handsMatch[which]+delta)%360+360)%360;   // web-only fine adjust
  _renderHands();
}
function handsCalSave(){
  // We commanded minute=0, hour=90; the user matched the web to the physical
  // hands, so physical_angle = offset + value*2  ->  offset = matched - value*2.
  const minOff=((handsMatch.min-0)%360+360)%360;
  const hrOff=((handsMatch.hr-180)%360+360)%360;
  fetch('/api/watch/'+encodeURIComponent(_handsSerial)+'/hands-cal/'+minOff.toFixed(1)+'/'+hrOff.toFixed(1),{method:'POST'})
    .then(r=>r.json()).then(d=>{
      if(d&&d.ok){handsCal=d.cal; toast('hands calibrated'); handsSetMode('time');}
      else toastErr('calibrate save failed');
    }).catch(()=>toastErr('calibrate save failed'));
}
// Choreography — presets in the calibrated space; each drives motor_move_all.
function handsGoto(minA,hrA){
  handsVal={min:angleToVal(minA,handsCal.min_deg), hr:angleToVal(hrA,handsCal.hr_deg)};
  _renderHands(); handsCommit();
}
function handsOverlap(){handsGoto(0,0); toast('hands overlapped at 12');}
function handsOppose(){handsGoto(0,180); toast('hands opposed (12-6 line)');}
function handsPark(){handsGoto(180,180); toast('hands parked at 6');}
function handsSpin(){
  let step=0; const start={min:handsVal.min,hr:handsVal.hr};
  const iv=setInterval(()=>{
    step++;
    handsVal={min:(start.min+step*30)%180, hr:(start.hr+step*30)%180};
    _renderHands(); handsCommit();
    if(step>=6)clearInterval(iv);   // 6 x 30 = 180 steps = one full turn, back to start
  },500);
}
function _renderHandsPanel(position){
  const box=document.getElementById('wimghands'); if(!box)return;
  const tab=(m,l,t)=>`<button class="hmode${handsMode===m?' on':''}" title="${t}" onclick="handsSetMode('${m}')">${l}</button>`;
  const cur=position!=null?`<span class="dim mono" title="driver step counter (raw; re-synced on any move)">${esc(position)}</span>`:'';
  const act=(fn,l,t)=>`<button class="cc-act mini" onclick="${fn}" title="${t}">${l}</button>`;
  let body='';
  if(handsMode==='time')
    body=`<span class="dim">the web mirrors the clock</span>`+act('handsToTime()','Set watch to time','drive the physical hands to the current time');
  else if(handsMode==='free')
    body=`<span class="dim">grab a hand and rotate</span>`+
      `<span class="hchoreo">`+act('handsOverlap()','Overlap','both hands to 12')+
      act('handsOppose()','Oppose','a straight 12-6 line')+
      act('handsPark()','Park','both hands to 6, clearing the top of the dial')+
      act('handsSpin()','Spin','both hands sweep a full turn')+`</span>`;
  else
    body=`<span class="dim">drag each web hand onto your watch&rsquo;s real hand, then Match</span>`+
      `<span class="hcal">min<button class="spin-b" onclick="handsCalNudge('min',-2)">&minus;</button>`+
      `<button class="spin-b" onclick="handsCalNudge('min',2)">+</button> `+
      `hr<button class="spin-b" onclick="handsCalNudge('hr',-2)">&minus;</button>`+
      `<button class="spin-b" onclick="handsCalNudge('hr',2)">+</button>`+
      act('handsCalSave()','Match','learn the motor offset from your match')+`</span>`;
  box.innerHTML=`<div class="wimg-ctl-r hmodes">${tab('time','Time','read-only: the web shows the clock')}`+
    `${tab('free','Free','grab and rotate a hand to move the real hand')}`+
    `${tab('calibrate','Calibrate','teach the web where the real hands are')}${cur}</div>`+
    `<div class="wimg-ctl-r">${body}</div>`;
}
function wimgPlace(){
  // Anchor to the click and flip above if it would run off the bottom, like
  // the Control Center — images load async, so this is called again on each
  // image's onload once the real panel size is known.
  const o=document.getElementById('wimg');
  if(o.style.display!=='block'||_wimgMoved)return;   // don't re-anchor a user-dragged window
  const h=o.offsetHeight, w=o.offsetWidth;
  let left=Math.min(wimgAX, window.innerWidth-w-8);
  let top=wimgAY+10;
  if(top+h>window.innerHeight-8) top=wimgAY-h-10;
  o.style.left=Math.max(8,left)+'px'; o.style.top=Math.max(8,top)+'px';
}
// Drag the live view by its title bar, like the Control Center — handy for
// calibration (park the window beside the physical watch). Sets _wimgMoved so
// wimgPlace() stops re-anchoring it on image loads.
function wimgDragStart(e){
  if(e.target.classList&&e.target.classList.contains('wimg-x'))return;   // not the close X
  dragStart('wimg',e.clientX,e.clientY);
  _wimgMoved=true; e.preventDefault();
}
// Re-grab the live screen. The composite already knows how to paint it, so
// this is just loadShot again with a fresh cache-buster.
function shotRefresh(serial,res){
  const cap=document.getElementById('shotcap');
  if(cap)cap.textContent='capturing\u2026';
  loadShot(serial,res);
}
// Save it. doScreenshot opened a new tab and left the file to the user; an
// anchor with `download` hands it straight to the browser's save flow and
// keeps the panel where it is.
function shotDownload(serial,codename){
  const a=document.createElement('a');
  a.href='/api/watch/'+encodeURIComponent(serial)+'/screenshot.jpg?t='+Date.now();
  a.download=(codename||serial)+'-'+new Date().toISOString().replace(/[:.]/g,'-')+'.jpg';
  document.body.appendChild(a);a.click();a.remove();
  toast('downloading screenshot\u2026');
}
function loadShot(serial,res){
  const suffix=res?' · '+res:'';
  fetch('/api/watch/'+encodeURIComponent(serial)+'/screenshot.jpg?t='+Date.now())
    .then(r=>{if(!r.ok)throw 0;const st=r.headers.get('X-Screenshot-Stale');
      const ts=+r.headers.get('X-Screenshot-Ts')||0;
      return r.blob().then(b=>({b,st,ts}));})
    .then(({b,st,ts})=>{const img=document.getElementById('shotimg'),
      cap=document.getElementById('shotcap');
      // The caption is set to "capturing…" before the fetch, so EVERY path out
      // of here has to resolve it. Returning early on a missing image left it
      // saying "capturing…" forever on a hands watch (narwhal): the composite
      // removes the screenshot layers on purpose to show the physical dial, so
      // the fetch succeeds and there is simply nothing to paint it into.
      if(!cap&&!img)return;
      if(!img){
        cap.className='wimg-cap';
        cap.textContent='captured — this view has no screen layer to paint it into';
        return;
      }
      img.onload=wimgPlace; img.src=URL.createObjectURL(b);
      if(!cap)return;
      if(st){img.classList.add('shot-stale');cap.className='wimg-cap warn';
        cap.textContent='stale screen'+(ts?' · '+fmtAge(ts)+' ago':'')+suffix;}
      else{cap.className='wimg-cap';cap.textContent='live screen'+suffix;}})
    .catch(()=>{
      const box=document.getElementById('shotbox');
      if(box){box.remove();return;}                      // side-by-side: drop the box
      const s=document.getElementById('shotimg');if(s)s.remove();   // composite: keep black fill
      const c=document.getElementById('shotcap');if(c){c.className='wimg-cap';c.textContent='screen off';}
    });
}
function closeWatchImg(){document.getElementById('wimg').style.display='none';_compo=null;_handsDrag=null;_drag=null;_handsDevEl=null;handsMode='time';}
document.addEventListener('keydown',e=>{if(e.key==='Escape'){closeWatchImg();closeControl();closeMenu();panelHideAll();}});
// ── Fleet Registry: every watch ever seen, with a Log of what changed ────────
// ── Guided setup ────────────────────────────────────────────────────────────
// The rig's own discipline, encoded: empty the bus, replug the hub, map it
// BARE, then onboard watches ONE AT A TIME. Every step gates on what the
// hardware reports, never on the user asserting it happened — if a-d-b cannot
// see the change, the step has not happened.
// ── Guided setup ─────────────────────────────────────────────────────────────
// A state machine, not a fixed list of steps, because the first question
// depends on what is ALREADY plugged in. The commonest start is not a tidy
// empty bus: it is a watch that has been sitting in a USB port since before
// a-d-b was installed. Telling that user to "empty the bus" first asks them to
// undo the one thing they already did right.
//
//   scan        what is connected?  (entered automatically on open)
//   found       something is  -> keep it where it is, or move it to a hub
//   choose      nothing is    -> direct port / hub first / over WiFi
//   waitdirect  polling for a watch to appear on any port
//   hubclear    unplug the watches, plug the hub in bare
//   hubmap      register the bare hub
//   hubwatch    dock watches one at a time
//   orbit       add by IP with nothing plugged in at all
//   done        summary
//
// The user is NEVER asked to name a watch. The watch knows its own codename
// and a-d-b reads it; a codename is not something a new owner should have to
// look up. A name is only ever reported, and a failure to read one is shown
// as a failure rather than handed to the user as a form.
let _gState='scan', _gFound=[], _gBoxes=[], _gNoHub=false;
let _gAdopted=[], _gPoll=null, _gNote=null, _gSeen=[], _gDismissed=false;
let _gPort=null;      // capability of the port the found watch sits on
let _gHasSmart=false; // a mapped hub that announces per-port switching

function openGuide(){
  if(!panelShow('guide'))return;
  _gState='scan'; _gNote=null; _gAdopted=[]; _gBoxes=[]; _gNoHub=false;
  gBeatStart();
  renderGuide(); gScan();
  // After a tick, so the table it measures has been laid out.
  setTimeout(gAnchorBelowOrbit,0);
}
// Start the panel just under the Orbit header rather than at a guessed pixel
// offset: Orbit is always the last section, so everything a-d-b can currently
// show sits above it. The mask dims those rows but leaves them readable, and a
// first-time user watching a real row behave is reassured in a way an empty
// backdrop cannot manage. A guessed offset would drift the moment a section
// appeared or vanished -- which during onboarding is constantly.
//
// Only on open. Once the user drags the panel it is theirs, and a refresh must
// not yank it back.
function gAnchorBelowOrbit(){
  const p=document.getElementById('guide'); if(!p)return;
  const row=document.querySelector('.orbit-hdr');
  if(!row)return;                       // no Orbit section yet -> CSS default
  const top=Math.round(row.getBoundingClientRect().bottom+14);
  const lo=120, hi=Math.round(window.innerHeight*0.55);
  const at=Math.max(lo,Math.min(top,hi));
  p.style.top=at+'px';
  p.style.maxHeight='calc(96vh - '+at+'px)';
}
function closeGuide(){
  gStopPoll(); gBeatStop();
  _gDismissed=true;      // do not spring back open on the next refresh
  panelHide('guide');
}
// While this panel is on screen a-d-b holds off fleet-wide corrections -- above
// all the USB-mode aligner, which would otherwise switch the mode of the very
// watch the user is plugging in, and silently undo a watch they connected in
// SSH mode on purpose. The gate is the panel being OPEN rather than the last
// request, because a user reading a screen that polls nothing would drop out
// of the window mid-guide. Closing releases it at once instead of leaving the
// fleet unmanaged for another minute.
let _gBeat=null;
function gBeatStart(){
  gBeatStop();
  fetch('/api/onboard/guide/ping').catch(()=>{});
  _gBeat=setInterval(()=>fetch('/api/onboard/guide/ping').catch(()=>{}),20000);
}
function gBeatStop(){
  if(_gBeat){clearInterval(_gBeat);_gBeat=null;}
  fetch('/api/onboard/guide/release').catch(()=>{});
}
function gStopPoll(){ if(_gPoll){clearInterval(_gPoll);_gPoll=null;} }
function gNote(cls,text){ _gNote={cls:cls,text:text}; renderGuide(); }
function gGuideOpen(){
  const p=document.getElementById('guide');
  return !!p && p.style.display!=='none';
}

// ── the screens ──────────────────────────────────────────────────────────────
// One greeting for both ways in: a fresh install and a rig that lost its
// config land on the same screen, and neither user wants to be told which of
// the two happened to them.
const GREETING='Hello! Docking bay is alive, but no ports are mapped yet.';
// What THIS socket can do, said at the moment the user is deciding whether a
// hub is worth digging out. The feature list is the honest half of that
// decision: a port that cannot switch power costs you four things and nothing
// else, so somebody with no hub should not feel locked out.
const NO_POWER_MEANS=
  'Everything except power works on such a port: the Control Center, readings, '+
  'flashing, backup and restore. Charging, drain tests, shelving and automatic '+
  'recovery need a port that can switch its own power — a powered hub that '+
  'supports per-port power switching.';
function gPortLine(){
  if(!_gPort)return 'Checking what this port can do…';
  if(_gPort.switchable===true)
    return 'This port CAN switch its own power, so every feature is available.';
  const why=_gPort.root
    ? 'This is a port on the computer itself — there is no hub between it and '+
      'the watch, so there is no per-port power switch to command.'
    : 'This port cannot switch its own power'+(_gPort.note?' — '+_gPort.note:'')+'.';
  return why+'\\n\\n'+NO_POWER_MEANS;
}
function gTestPort(){
  // The advertised flag is a CLAIM: hubs acknowledge a power command and flip
  // the status bit with VBUS still hot. The proof is the watch dropping off
  // the bus and coming back, which briefly cuts its power -- so it happens on
  // a button, never on its own.
  const w=_gFound[0]; if(!w)return;
  gNote('hold','cutting power to '+w.path+' for a moment and watching whether the watch drops…');
  fetch('/api/onboard/porttest/'+encodeURIComponent(w.path),
        {method:'POST',headers:{'Content-Type':'application/json'},
         body:JSON.stringify({serial:w.serial||''})})
    .then(r=>r.json()).then(d=>{
      if(!d||!d.ok){gNote('stop',(d&&d.error)||'the test could not run');return;}
      _gPort=d;
      gNote(d.switchable===true?'pass':(d.switchable===false?'stop':'hold'),
        d.switchable===true?'Confirmed: this port really cuts power. Every feature is available here.'
        :d.switchable===false?'This port does not cut power'+(d.note?' — '+d.note:'')+'.'
        :'Could not tell'+(d.note?' — '+d.note:'')+'.');
    }).catch(()=>gNote('stop','the test could not run'));
}
function gView(){
  if(_gState==='scan') return {
    t:'Setting up', i:'Checking what is already connected…', a:''};

  if(_gState==='found'){
    const list=_gFound.map(w=>'    '+(w.product||'watch')+'  on port '+w.path+
      (w.serial?'  ('+w.serial+')':'')).join('\\n');
    return {
      t:GREETING,
      i:(_gFound.length>1?'Found '+_gFound.length+' watches already connected'
                         :'Found a watch already connected')+
        ', plugged in and talking:\\n\\n'+list+'\\n\\n'+gPortLine()+'\\n\\n'+
        'Keep '+(_gFound.length>1?'them':'it')+' where '+(_gFound.length>1?'they are':'it is')+
        ', or move to a USB hub?',
      a:(_gPort&&_gPort.testable
          ? `<button class="btn" onclick="gTestPort()">Test this port</button> `:'')+
        `<button class="btn" onclick="gKeepHere()">Keep on this port</button>`+
        ` <button class="btn" onclick="gMoveToHub()">Move to a hub</button>`+
        ` <a href="#" class="gskip" onclick="gSkip();return false">skip setup</a>`};
  }

  if(_gState==='choose') return {
    t:GREETING,
    i:'Nothing is connected yet.\\n\\n'+
      'If a watch is already plugged in, switch ADB or SSH on in its settings — '+
      'until one of them is on, nothing here can see it.\\n\\n'+
      'How do you want to add your first watch?',
    a:`<button class="btn" onclick="gWaitDirect()">Straight into this computer</button>`+
      ` <button class="btn" onclick="gMoveToHub()">Set up a USB hub first</button>`+
      ` <button class="btn" onclick="gChooseOrbit()">Add a watch via WiFi</button>`+
      ` <a href="#" class="gskip" onclick="gSkip();return false">skip setup</a>`};

  if(_gState==='waitdirect') return {
    t:'Plug the watch in',
    i:'Connect the watch to any USB port on this computer. '+
      'It will be picked up and named on its own — nothing to click.',
    a:`<button class="btn" onclick="gScan()">start over</button>`};

  if(_gState==='hubclear') return {
    t:'Plug the hub in, with no watches on it',
    i:'If your hub has physical per-port buttons, switch them ALL off first. '+
      'Then unplug any watch that is still attached, and connect the hub.\\n\\n'+
      'Mapping an empty hub is what keeps a-d-b from powering a port that already '+
      'has a watch on it. It also avoids an enumeration storm: a hub full of '+
      'watches coming up at once floods the USB bus, and watches drop out or '+
      'appear half-detected.\\n\\n'+
      'A watch whose port power is off can still be attached: the data lines do '+
      'not run through the port switch, so it stays connected on its own battery.',
    a:`<button class="btn" onclick="gCheckEmpty()">The bus is clear</button>`};

  if(_gState==='hubmap') return {
    t:'Register the hub',
    i:'The bus is clear. a-d-b will record the hub and its ports. '+
      'No power is switched: whether a port can really cut its own power is '+
      'proven later, the first time it is used with a watch on it.',
    a:`<button class="btn" onclick="gDoMap()">Register it</button>`};

  if(_gState==='hubwatch') return {
    t:'Add watches, one at a time',
    i:'Now dock only ONE watch and switch its port power button on.\\n\\n'+
      'Repeat for each watch, one at a time — that is how each one can be told '+
      'apart by the port it appeared on. It is named automatically; you never '+
      'need to know its codename.',
    a:`<button class="btn" onclick="gCheckWatch()">I docked one</button>`+
      ` <button class="btn" onclick="gDone()">Finished</button>`};

  if(_gState==='orbit') return {
    t:'Add a watch over WiFi',
    i:'With nothing plugged in, a watch on the same network can still be added '+
      'by its address. That gives the Control Center and the diagnostics pull; '+
      'flashing and power features need a cable.',
    a:`<input id="gorbip" class="ginput" type="text" spellcheck="false" autocomplete="off" `+
      `placeholder="watch IP or hostname" onkeydown="if(event.key==='Enter')gDoOrbit()">`+
      ` <button class="btn" onclick="gDoOrbit()">Add</button>`};

  const ok=_gAdopted.filter(x=>x.ok);
  // No "add another" button. Restarting the scan would re-find the watch just
  // onboarded -- it is still docked and still powered -- and greet the user
  // with "found 2 watches already connected". Adding watches is a physical
  // sequence, not a wizard loop: dock the next one, and it appears by itself.
  return {
    t:ok.length?'Set up':'Nothing was added',
    i:(ok.length?ok.map(x=>'  ✓  '+x.label).join('\\n')+
        '\\n\\n'+(ok.length>1?'They are':'It is')+' on the main screen now.'
      :'No watch was added.')+
      (ok.length?'\\n\\nTo add more, close this window and dock them one at a time. '+
                 'Each new watch appears on its own row as it comes up — there is '+
                 'nothing further to click here.':'')+
      (ok.length&&!_gNoHub
        ?'\\n\\nWhen you are finished with a watch, SHELVE it from its row. '+
         'Shelved is the word here for properly put away: the watch is shut '+
         'down first and only then does its port power go off. That order is the '+
         'whole point — a watch that merely loses power without being shut down '+
         'keeps running on its own battery, draining, while looking switched off '+
         'from the outside.':'')+
      (_gHasSmart&&ok.length
        ?'\\n\\nThe hub\u2019s other ports are still powered, so any watch docked there '+
         'would come up on its own. Switching the unused ones off now leaves the '+
         'rig dark until you choose otherwise. Ports with a watch on them are left '+
         'alone \u2014 those want shelving, not a power cut.':'')+
      (_gNoHub?'\\n\\nWithout a hub that can switch its ports, charging, drain tests '+
               'and shelving stay unavailable. Everything else works.':''),
    a:(_gHasSmart&&ok.length
        ?`<button class="btn" onclick="gPortsOff()">Switch unused ports off</button> `:'')+
      `<button class="btn" onclick="closeGuide()">Close</button>`};
}
function renderGuide(){
  const p=document.getElementById('guide'); if(!p)return;
  const v=gView();
  const note=_gNote?`<div class="gread ${_gNote.cls}">${esc(_gNote.text)}</div>`:'';
  p.innerHTML='<div class="reg-hd"><b>Guided setup</b>'+
    '<a href="#" class="reg-x" onclick="closeGuide();return false">&times;</a></div>'+
    '<div class="reg-body gwrap">'+
      `<div class="gtitle">${esc(v.t)}</div>`+
      `<div class="ginstr">${esc(v.i)}</div>`+
      note+
      `<div class="gacts">${v.a}</div>`+
    '</div>';
}

// ── actions ──────────────────────────────────────────────────────────────────
function gScan(){
  gStopPoll();
  _gState='scan'; _gAdopted=[]; gNote('hold','looking at what is connected…');
  fetch('/api/onboard/guide/bus').then(r=>r.json()).then(d=>{
    _gFound=d.watches||[];
    _gState=_gFound.length?'found':'choose';
    _gNote=null; _gPort=null; renderGuide();
    if(_gFound.length)
      fetch('/api/onboard/portinfo/'+encodeURIComponent(_gFound[0].path))
        .then(r=>r.json()).then(d2=>{if(d2&&d2.ok){_gPort=d2;renderGuide();}})
        .catch(()=>{});
  }).catch(()=>gNote('stop','could not read the USB bus'));
}
// Naming is automatic and serialized: each one is an ADB round-trip to the
// watch, and asking several at once would interleave on one adb server.
function gAdoptAll(list,then){
  const out=[];
  const next=i=>{
    if(i>=list.length){ _gAdopted=_gAdopted.concat(out); then(out); return; }
    const w=list[i];
    if(!w.serial){
      out.push({ok:false,label:(w.product||w.path)+' — no serial on the bus'});
      next(i+1); return;
    }
    fetch('/api/onboard/identify/'+encodeURIComponent(w.serial),{method:'POST'})
      .then(r=>r.json()).then(d=>{
        out.push(d&&d.ok?{ok:true,label:d.codename+'  on '+w.path}
                        :{ok:false,label:(w.product||w.serial)+' — '+((d&&d.error)||'did not answer')});
        next(i+1);
      }).catch(()=>{out.push({ok:false,label:w.serial+' — did not answer'});next(i+1);});
  };
  gNote('hold','reading '+list.length+' watch(es)…'); next(0);
}
function gKeepHere(){
  _gNoHub=true;
  gAdoptAll(_gFound,()=>{ gGoDone(); refresh(); });
}
function gMoveToHub(){ _gState='hubclear'; _gNote=null; renderGuide(); }
function gChooseOrbit(){ _gState='orbit'; _gNote=null; renderGuide(); }
function gWaitDirect(){
  _gNoHub=true; _gState='waitdirect'; _gNote=null; renderGuide();
  fetch('/api/onboard/guide/bus').then(r=>r.json()).then(d=>{
    _gSeen=(d.watches||[]).map(w=>w.path);
    gStopPoll(); _gPoll=setInterval(gPollDirect,2000);
  }).catch(()=>gNote('stop','could not read the USB bus'));
}
function gPollDirect(){
  fetch('/api/onboard/guide/bus').then(r=>r.json()).then(d=>{
    const fresh=(d.watches||[]).filter(w=>_gSeen.indexOf(w.path)<0);
    if(!fresh.length)return;
    gStopPoll();
    gAdoptAll(fresh,()=>{ gGoDone(); refresh(); });
  }).catch(()=>{});
}
function gCheckEmpty(){
  // bus_power, not bus: a watch whose port power is off stays on the bus,
  // running on its own battery, and looks to the user like a stale entry --
  // they can see the port LED is dark. Saying so turns "why is this thing
  // still listed" into "that one is on battery, unplug it".
  gNote('hold','checking the bus…');
  fetch('/api/onboard/guide/bus_power').then(r=>r.json()).then(d=>{
    const w=d.watches||[];
    if(!w.length){ _gState='hubmap'; _gNote=null; renderGuide(); return; }
    gNote('hold',w.length+' still connected — unplug '+(w.length>1?'these':'this')+' first:\\n'+
      w.map(x=>'    '+x.path+'  '+(x.product||'?')+
        (x.powered===false?'   (port power is OFF — still attached, running on its own battery)':'')
      ).join('\\n'));
  }).catch(()=>gNote('stop','could not read the USB bus'));
}
function gDoMap(){
  gNote('hold','registering the hub…');
  fetch('/api/onboard/map_hubs',{method:'POST'}).then(r=>r.json()).then(d=>{
    if(!d||!d.ok){ gNote('stop',(d&&d.error)||'no hub found — is it plugged in?'); return; }
    // Group the chips into BOXES. One physical hub reports as several hubs --
    // a 16-port box is typically five chips -- so listing them raw tells a new
    // user they own ten hubs, which is the wrong model at the exact moment
    // they are forming one.
    _gBoxes=d.hubs||[];
    const boxes={};
    _gBoxes.forEach(h=>{
      const key=h.name||String(h.location).split('.')[0];
      const b=boxes[key]||(boxes[key]={key:key,chips:0,ports:0,ppps:0});
      b.chips++; b.ports+=(h.ports||0); if(h.ppps)b.ppps++;
    });
    const list=Object.keys(boxes).map(k=>boxes[k]);
    const smart=list.filter(b=>b.ppps>0).length;
    _gNoHub=(smart===0);
    _gHasSmart=(smart>0);
    _gState='hubwatch';
    gNote(smart?'pass':'hold',
      list.map(b=>(b.ppps?'✓ ':'✗ ')+b.key+' — '+b.ports+' ports'+
        (b.chips>1?' across '+b.chips+' internal chips (normal: one box reports as several)':'')+
        (b.ppps?' — announces per-port power switching'
               :' — does not announce per-port power switching')).join('\\n')+
      (smart?'\\n\\nAnnouncing it is not proof of it: a hub can acknowledge a power '+
             'command with the power still on. Each port is confirmed the first '+
             'time it is used with a watch on it.'
            :'\\n\\nNo hub here announces per-port power switching. Watches on them '+
             'still work; charging, drain tests and shelving do not.'));
    refresh();
  }).catch(()=>gNote('stop','could not register the hub'));
}
function gCheckWatch(){
  fetch('/api/onboard/guide/bus').then(r=>r.json()).then(d=>{
    const all=d.watches||[];
    const fresh=all.filter(w=>_gSeen.indexOf(w.path)<0);
    if(!fresh.length){
      gNote('hold','No new watch yet. Check the port’s physical switch, the cradle seating, and that the port is powered on.');
      return;
    }
    if(fresh.length>1){
      gNote('stop','More than one watch appeared — switch the others off and add them one at a time:\\n'+
        fresh.map(w=>'    '+w.path+'  '+(w.product||'?')).join('\\n'));
      return;
    }
    _gSeen=all.map(w=>w.path);
    gAdoptAll(fresh,out=>{
      const last=out[out.length-1];
      gNote(last&&last.ok?'pass':'stop',
        (last?last.label:'')+'\\n\\n'+_gAdopted.filter(x=>x.ok).length+
        ' added so far. Dock the next one, or finish.');
      refresh();
    });
  }).catch(()=>gNote('stop','could not read the USB bus'));
}
function gDoOrbit(){
  const el=document.getElementById('gorbip'); if(!el)return;
  const ip=(el.value||'').trim(); if(!ip){el.focus();return;}
  gNote('hold','looking for a watch at '+ip+'…');
  fetch('/api/orbit/launch/'+encodeURIComponent(ip),{method:'POST'})
    .then(r=>r.json()).then(d=>{
      if(d&&d.ok){
        _gAdopted.push({ok:true,label:(d.member.codename||d.member.serial)+'  over WiFi'});
        _gNoHub=true; gGoDone(); refresh();
      }else gNote('stop',(d&&d.error)||'no watch answered there — is it on WiFi with SSH enabled?');
    }).catch(()=>gNote('stop','could not reach that address'));
}
function gPortsOff(){
  // Offered, never automatic, and never on an occupied port -- a watch that
  // loses VBUS without being shut down first keeps running on its battery.
  gNote('hold','switching unused ports off, one at a time…');
  fetch('/api/onboard/ports_off',{method:'POST'}).then(r=>r.json()).then(d=>{
    if(!d||!d.ok){gNote('stop',(d&&d.error)||'could not switch the ports');return;}
    const bits=[];
    if(d.off.length)bits.push(d.off.length+' port(s) switched off');
    if(d.already_off.length)bits.push(d.already_off.length+' already off');
    if(d.occupied.length)bits.push(d.occupied.length+' left alone (a watch is on them — '+
      'shelve those from their row so the watch is shut down first)');
    if(d.failed.length)bits.push(d.failed.length+' could not be switched: '+d.failed.join(', '));
    gNote(d.failed.length?'stop':'pass',bits.join('\\n')||'nothing to switch');
    refresh();
  }).catch(()=>gNote('stop','could not switch the ports'));
}
function gDone(){ gGoDone(); }
// Every route into the summary goes through here, so the mode switch cannot be
// forgotten on one of them. Finishing the guide lands the user in USER mode:
// somebody who needed the guide is not looking for the drain lab, the
// workbench and the compile cluster on their first screen. Skipping does the
// opposite -- only somebody who knows what this is skips the introduction --
// so it leaves DEVELOPER mode alone and simply gets out of the way.
function gGoDone(){
  gStopPoll(); _gState='done'; _gNote=null;
  if(_gAdopted.some(x=>x.ok))setMode('user');
  renderGuide();
}
function gSkip(){ setMode('developer'); closeGuide(); }
// Every floating panel is a <div id="X"> with a <div id="Xmask"> behind it, so
// showing and hiding one is the same three lines each time. It was written out
// eight times — four panels x open/close — which is how `msgs` and `guide`
// ended up missing from the Escape handler: each new panel had to remember to
// join every list by hand.
function panelShow(id){
  const p=document.getElementById(id), m=document.getElementById(id+'mask');
  if(!p)return null;
  p.style.display='block'; if(m)m.style.display='block';
  return p;
}
function panelHide(id){
  const p=document.getElementById(id), m=document.getElementById(id+'mask');
  if(p)p.style.display='none'; if(m)m.style.display='none';
}
// Close every panel, found by class rather than by a list a new panel has to be
// added to. Escape closed only the two that existed when it was written.
function panelHideAll(){
  const all=document.querySelectorAll?document.querySelectorAll('.regpanel'):[];
  (all.forEach?all:[]).forEach(p=>{if(p&&p.id)panelHide(p.id);});
}
function openRegistry(){
  const p=panelShow('reg'); if(!p)return;
  p.innerHTML='<div class="reg-hd"><b>Fleet Registry</b><span class="dim">loading&hellip;</span><a href="#" class="reg-x" onclick="closeRegistry();return false">&times;</a></div>';
  fetch('/api/registry').then(r=>r.json()).then(renderRegistry).catch(()=>{
    p.querySelector('.dim').textContent='could not load';});
}
function closeRegistry(){
  panelHide('reg');
}
let _regData=null,_regOpen={};   // cached payload; serial -> expanded?
function renderRegistry(d){
  const p=document.getElementById('reg');if(!p)return;
  if(d)_regData=d;
  const ws=(_regData&&_regData.watches)||[];
  const F=(r,k)=>(r.fields&&r.fields[k]!=null)?r.fields[k]:null;
  let rows='';
  ws.forEach(r=>{
    const cn=F(r,'codename')||'<span class="dim">unknown</span>';
    const src=r.last_source||'?';
    const seen=r.last_seen?fmtAge(r.last_seen)+' ago':'';
    const kv=[F(r,'kernel')?'kernel '+esc(F(r,'kernel')):'',F(r,'qt')?'Qt '+esc(F(r,'qt')):'',
      F(r,'boot_adb_s')!=null?'boot '+esc(String(F(r,'boot_adb_s')))+'s'+(F(r,'boot_ui_s')!=null?' (ui '+esc(String(F(r,'boot_ui_s')))+'s)':''):''
    ].filter(Boolean).join(' &middot; ');
    const nlog=(r.log||[]).length;
    const open=!!_regOpen[r.serial];
    const chevron=nlog?`<span class="reg-chev">${open?'&#9660;':'&#9654;'}</span>`:'';
    rows+=`<tr class="reg-row${nlog?' has-log':''}"${nlog?` onclick="toggleRegLog('${jsq(r.serial)}')"`:''}>`+
      `<td>${chevron}<b class="cn">${typeof cn==='string'&&cn[0]!=='<'?esc(cn):cn}</b></td>`+
      `<td class="dim mono">${esc(r.serial)}</td>`+
      `<td><span class="cbadge ${src==='orbit'?'wifi':(src==='ssh'?'ssh':'adb')}">${esc(src)}</span> <span class="dim">${seen}</span></td>`+
      `<td class="dim">${kv||'&mdash;'}</td>`+
      `<td class="dim">${nlog?nlog+' change'+(nlog>1?'s':''):'&mdash;'}</td></tr>`;
    if(open&&nlog){
      const entries=(r.log||[]).slice().reverse().map(e=>{
        const ch=Object.entries(e.changes||{}).map(([k,v])=>`${esc(k)}: <span class="dim">${esc(String(v[0]))}</span> &rarr; ${esc(String(v[1]))}`).join('<br>');
        return `<div class="reg-le"><span class="reg-when" title="${new Date(e.ts*1000).toLocaleString()}">${fmtAge(e.ts)} ago</span><span class="dim">${esc(e.source||'')}</span><div>${ch}</div></div>`;
      }).join('');
      rows+=`<tr class="reg-logrow"><td colspan="5"><div class="reg-log">${entries}</div></td></tr>`;
    }
  });
  p.innerHTML=
    `<div class="reg-hd"><b>Fleet Registry</b><span class="dim">${ws.length} hull${ws.length===1?'':'s'} on record</span>`+
    `<a href="#" class="reg-x" onclick="closeRegistry();return false">&times;</a></div>`+
    `<div class="reg-body">`+(ws.length
      ?`<table class="reg-t"><thead><tr><th>codename</th><th>serial</th><th>last seen</th><th>latest</th><th>log</th></tr></thead><tbody>${rows}</tbody></table>`
      :'<p class="dim" style="padding:16px">No watches on record yet — connect or launch one and it appears here.</p>')+
    `</div>`+
    // Fleet-scope ACTIONS live here, not in the top row. The top row carries
    // persistent UI state (view toggles, the USB-mode policy); a sweep is a
    // rare one-shot operation and does not belong beside them.
    `<div class="reg-foot">${sweepControl()}</div>`;
}
// The sweep's whole lifecycle on one control.
//
// It used to be a link that fired and forgot. Declining its SECOND confirm
// returned after /prepare had already cut VBUS on every socket, so the rig sat
// fully dark with nothing on screen admitting it — and on this rig a watch that
// loses VBUS without a delivered poweroff keeps running on battery, invisible.
// That is the sturgeon-to-0% failure, fleet-wide, reachable by pressing Cancel.
//
// So the control carries state instead: idle -> armed (sockets are OFF, with a
// way back) -> running. No modal can express "the rig is dark right now".
let sweepState='idle',sweepPorts=0,sweepHeld='';
function sweepControl(){
  if(sweepState==='armed')
    return `<div class="sweep armed"><b>&#9888; ${ux('sweep armed','ready')} &mdash; all ${sweepPorts} sockets are OFF</b>`+
      (sweepHeld?`<div class="dim">${esc(sweepHeld)}</div>`:'')+
      `<div class="dim">Equip every socket with a watch, then run it. Watches left unpowered keep their charge; they are not draining.</div>`+
      `<div class="sweep-acts"><button class="btn" onclick="sweepRun()">${ux('Run the sweep','Set them up')}</button>`+
      `<button class="btn" onclick="sweepRestore()">Restore power &mdash; cancel</button></div></div>`;
  if(sweepState==='running')
    return `<div class="sweep"><b>${ux('sweeping','setting up')}&hellip;</b> <span class="dim">one socket at a time</span>`+
      `<div class="sweep-acts"><button class="btn" onclick="sweepSkip()">${ux('Skip this port','Skip this socket')}</button></div></div>`;
  return `<div class="sweep"><button class="btn sweep-arm" onclick="sweepArm()">&#9888; ${ux('Onboard sweep','Set up all sockets')}</button>`+
    `<div class="dim">${ux('Powers every socket off, then onboards them one at a time. You confirm once the sockets are equipped.','Switches every socket off, then sets up your watches one at a time. Put a watch in each socket, then confirm.')}</div></div>`;
}
function sweepPaint(){const p=document.getElementById('reg');if(p&&p.style.display!=='none')renderRegistry();}
function sweepArm(){
  toast('powering all sockets off\u2026');
  fetch('/api/onboard-sweep/prepare',{method:'POST'}).then(r=>r.json()).then(d=>{
    if(!d.ok){toastErr('sweep prepare failed');return;}
    sweepState='armed';sweepPorts=d.ports;
    sweepHeld=d.held?`${d.held} socket(s) left POWERED and skipped \u2014 ${d.held_detail}`:'';
    sweepPaint();refresh();
  }).catch(()=>toastErr('sweep prepare failed'));
}
function sweepRestore(){
  // The way out of the armed state. Without this, aborting left every socket
  // dark and every watch quietly on battery.
  toast('restoring port power\u2026');
  fetch('/api/onboard-sweep/restore',{method:'POST'}).then(r=>r.json()).then(d=>{
    toastRes(d.ok, `power restored to ${d.ports} socket(s)`, 'restore failed \u2014 power ports on by hand');
    sweepState='idle';sweepPaint();refresh();
  }).catch(()=>{toastErr('restore failed \u2014 power ports on by hand');sweepState='idle';sweepPaint();});
}
function sweepRun(){
  sweepState='running';sweepPaint();
  const box=document.getElementById('sweeplog'),body=document.getElementById('sweeplogbody');
  body.textContent='';box.style.display='block';
  const es=new EventSource('/api/onboard-sweep/run');
  es.onmessage=ev=>{body.textContent+=ev.data+'\\n';box.scrollTop=box.scrollHeight};
  es.addEventListener('done',()=>{body.textContent+='\\n\\u2014 finished \\u2014\\n';es.close();
    sweepState='idle';sweepPaint();refresh();});
  es.onerror=()=>{body.textContent+='\\n(stream closed)\\n';es.close();
    sweepState='idle';sweepPaint();refresh();};
}
function toggleRegLog(serial){_regOpen[serial]=!_regOpen[serial];renderRegistry();}
// ── Bluetooth scan + pair (Orbit port, rung 1-2) ─────────────────────────────
let _btData=null;
function openBtScan(){
  if(!panelShow('bt'))return;
  if(_btData)renderBt(); else btScan();
}
function closeBt(){panelHide('bt');}
function btScan(){
  const p=document.getElementById('bt'); if(!p)return;
  p.innerHTML='<div class="reg-hd"><b>&#x1F50D; Bluetooth scan</b><span class="dim">scanning 8s&hellip;</span><a href="#" class="reg-x" onclick="closeBt();return false">&times;</a></div>';
  fetch('/api/bt/scan/8',{method:'POST'}).then(r=>r.json()).then(d=>{_btData=d;renderBt();})
    .catch(()=>{const s=p.querySelector('.dim');if(s)s.textContent='scan failed';});
}
function renderBt(){
  const p=document.getElementById('bt'); if(!p)return;
  const ds=(_btData&&_btData.devices)||[];
  const rows=ds.map(d=>{
    const nm=d.in_fleet?`<b class="cn">${esc(d.codename||d.name)}</b>`:`<span class="dim">${esc(d.name||d.mac)}</span>`;
    const badge=d.in_fleet?' <span class="cbadge wifi">fleet</span>':'';
    const act=d.paired?'<span class="cbadge adb">paired</span>'
      :`<button class="btn" onclick="btPair('${jsq(d.mac)}','${jsq(d.codename||d.name||d.mac)}')">Pair</button>`;
    return `<tr class="reg-row"><td>${nm}${badge}</td><td class="dim mono">${esc(d.mac)}</td><td class="dim">${d.rssi!=null?d.rssi+' dBm':''}</td><td>${act}</td></tr>`;
  }).join('');
  const fleet=ds.filter(d=>d.in_fleet).length;
  p.innerHTML=`<div class="reg-hd"><b>&#x1F50D; Bluetooth scan</b><span class="dim">${ds.length} found &middot; ${fleet} in fleet</span>`+
    `<a href="#" onclick="btScan();return false" style="margin-left:auto;color:#8b949e;text-decoration:none;font-size:12px" title="scan again">&#x21bb; rescan</a>`+
    `<a href="#" class="reg-x" onclick="closeBt();return false">&times;</a></div>`+
    `<div class="reg-body"><table class="reg-t"><thead><tr><th>device</th><th>mac</th><th>rssi</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
function btPair(mac,name){
  toast('pairing '+name+' — confirm on the watch');
  const p=document.getElementById('bt'),hd=p&&p.querySelector('.reg-hd .dim');
  if(hd)hd.textContent='pairing '+name+' — confirm on the watch…';
  fetch('/api/bt/pair/'+encodeURIComponent(mac),{method:'POST'}).then(r=>r.json()).then(d=>{
    toastRes(d&&d.ok, ('paired '+name), ('pair failed'+(d&&d.error?': '+d.error:'')));
    _btData=null; btScan();
  }).catch(()=>toastErr('pair failed'));
}
function mi(cls,label,fn,dis,title){return `<button class="menu-item ${cls}"${dis?` disabled title="${title||'not available yet'}"`:` onclick="${fn};closeMenu()"`}>${label}</button>`;}
// A DESTRUCTIVE menu item: it arms on the first click and commits on the
// second, instead of firing behind a modal.
//
// The obvious alternative — wrap every wipe in confirm() — is what the UI
// already does five times a session (sweep twice, dump, restore, flash 2.x),
// and it is why "Flash nightly" having no confirm at all went unnoticed: a
// dialog you dismiss by reflex is not a decision. Arming puts the warning ON
// the control, in place, and makes the destructive step a second deliberate
// act. It also degrades honestly — an armed control that is never confirmed
// simply disarms, where an abandoned modal leaves nothing behind at all.
//
// The armed state is per-menu and dies with it, so a menu closed and reopened
// is disarmed. That is deliberate: arming should not survive looking away.
function midanger(cls,label,fn,what,dis,title){
  if(dis)return mi(cls+' danger',label,null,true,title);
  const id='arm'+(_armSeq++);
  return `<button class="menu-item ${cls} danger" id="${id}" onclick="armGo(this,${JSON.stringify(fn).replace(/"/g,'&quot;')},${JSON.stringify(what).replace(/"/g,'&quot;')})">${label}</button>`;
}
let _armSeq=0;
function armGo(el,fn,what){
  if(el.dataset.armed==='1'){closeMenu();(new Function(fn))();return;}
  // Disarm any sibling first — two armed destructive items at once is exactly
  // the confusion this is meant to remove. A row button has no menu around it,
  // so there is nothing to disarm and nothing to look up.
  const menu=el.closest('.menu');
  if(menu)menu.querySelectorAll('.menu-item.danger[data-armed="1"]').forEach(b=>{
    b.dataset.armed='0';b.textContent=b.dataset.label||b.textContent;});
  el.dataset.label=el.textContent;
  el.dataset.armed='1';
  el.textContent='\u26a0 '+what+' \u2014 click again';
}
// The row's actions fold into one Execute menu: each former button becomes a
// group header, its items listed indented beneath, all visible at once (no
// nested submenus). Each group is a content-builder returning just its items;
// menuExecute composes them under headers. grpHd is a header, grpBox indents a
// group's items beneath it.
function menuIdent(name,slot,mode){
  const m=mode?` \u00b7 <b>${esc(mode)}</b>`:'';
  return `<div class="menuid">${esc(name||'\u2014')} \u00b7 ${esc(slot)}${m}</div>`;
}
function grpHd(label){return `<div class="exgrp-hd">${label}</div>`;}
function grpBox(items){return `<div class="exgrp">${items}</div>`;}
function grpPower(slot,charging,draining,powered,noSw){
  // Charge belongs here — it is what the power state of a docked watch is FOR.
  // The drain test does not: it takes the watch out of service for hours to
  // produce a wearability verdict, which is workbench work, not a situational
  // power action. It moved to the Workbench group (and stays on the wear dot,
  // where its verdict lands).
  return (charging?mi('ch','Stop charge',`doStopCharge('${slot}')`):mi('ch','Charge',`doCharge('${slot}')`,noSw))+
    '<div class="menu-sep"></div>'+
    (powered?mi('po','Power off',`doPoweroff('${slot}')`):'')+
    mi('rb','Reboot',`doReboot('${slot}')`)+
    devOnly(mi('bl','Bootloader',`doBootloader('${slot}')`));
}
// A watch in the bootloader used to get no Power menu at all — a dead end in
// the UI exactly where the watch needs steering. The same intents apply, they
// just travel over fastboot; charge and drain are omitted because both need
// battery reads the bootloader does not serve.
function grpPowerFb(slot,powered){
  return '<div class="menu-hd">in bootloader — fastboot actions</div>'+
    mi('rb','Continue boot',`doContinue('${slot}')`)+
    mi('rb','Reboot',`doReboot('${slot}')`)+
    '<div class="menu-sep"></div>'+
    mi('bl','Cycle bootloader',`doBootloader('${slot}')`)+
    mi('bl','Recovery',`doRecovery('${slot}')`)+
    // Deliberately disabled, not hidden: the watch CAN power off from the
    // bootloader, just not over the wire. rover and rubyfish have no `oem
    // poweroff` command at all, and cutting VBUS does not stop a fastboot
    // watch — it keeps running on battery until flat (measured). The
    // on-screen menu item works because a key press calls LK's shutdown
    // directly. Showing it greyed with the manual route is honest; hiding it
    // would imply the watch cannot be powered off, which is false.
    (powered?'<div class="menu-sep"></div>'+mi('po','Power off',null,true,
      'unavailable — select and confirm "Power off" in the fastboot on-screen menu'):'');
}
function grpWorkbench(slot,serial,wb,mode,sshIp,draining,noSw,hasWanze){
  // What is left here is what has no other home. Everything else moved to the
  // surface that already showed its result:
  //   USB mode   -> the connection pill / Connect tab (that pill IS the mode)
  //   Set time   -> Settings, beside the clock spinners
  //   Screenshot -> the live view, beside the screenshot itself
  //   Notify     -> Vitals, beside Buzz (both make the watch announce itself)
  // Each was a second copy of a control that already existed elsewhere; this
  // group had been collecting them because there was no rule for where an
  // action goes.
  return '<div class="menu-hd">watch stays on — power off when done</div>'+
    (wb?mi('wbx','End checkout',`doStopWb('${slot}')`):mi('wbx','Checkout (hold band)',`doWb('${slot}')`))+
    (draining?mi('dr','Stop drain test',`doStopDrain('${slot}')`)
             :mi('dr','Drain test',`doDrain('${slot}')`,noSw,'this port cannot switch its own power'))+
    (hasWanze
      ?mi('info','Remove wanze',`doWanze('${serial||''}',1)`,!serial,'needs an identified watch')
      :mi('info','Deploy wanze',`doWanze('${serial||''}',0)`,!serial,'needs an identified watch'))+
    mi('info','Collect diagnostics',`doDiag('${slot}')`);
}
function grpCapture(slot,serial){
  return mi('','Backup data',`doBackup('${slot}')`)+
    devOnly(mi('info','Fastboot report',`doFbReport('${slot}')`))+
    mi('dr',ux('Dump mmcblk0','Full backup (whole watch)'),`doDump('${serial||''}')`,!serial,'takes a full-disk backup in the background; the watch is held for the duration so nothing else disturbs the copy');
}
// WIPES THE WATCH — every item here destroys data on the device and none of
// them can be undone. They arm before they commit (see midanger); the group
// carries a red rail so the dangerous region reads before the labels do.
//
// Flash nightly used to call doFl directly with NO confirmation while its own
// siblings 2.1 and 2.0 went through a confirm. Same wipe, opposite
// treatment, and the unguarded one is the daily driver.
function grpWipe(slot,serial){
  return midanger('','Restore data',`doRestore('${slot}')`,'overwrite settings')+
    midanger('','Flash nightly',`doFl('${slot}')`,'wipe + flash nightly')+
    midanger('',"Flash 2.1",`doFl('${slot}','2.1')`,'wipe + flash 2.1')+
    midanger('',"Flash 2.0",`doFl('${slot}','2.0')`,'wipe + flash 2.0')+
    midanger('','Restore from dump',null,'restore from dump',true,'not yet implemented');
}
function menuExecute(ev,slot,isFb,charging,draining,powered,noSw,serial,wb,mode,sshIp,wear,codename,held,hasWanze){
  // A held watch is refused by the server for every port op, but the menu did
  // not know: it rendered fully enabled and the refusal arrived as a toast
  // AFTER the click. The badge existed and the guard existed; only the menu
  // never consulted them. Say it up front instead, and disable rather than
  // hide — hiding would imply the watch cannot do these things, which is false.
  if(held){
    openMenu(ev,menuIdent(codename,slot,'held: '+held)+
      `<div class="menu-hd heldnote">held for a ${esc(held)} — actions on this watch are refused until it ends or expires</div>`+
      grpBox(mi('','Charge',null,true,'held')+mi('','Power off',null,true,'held')+
             mi('','Reboot',null,true,'held')+mi('','Flash / restore',null,true,'held')));
    return;
  }
  openMenu(ev,
    menuIdent(codename,slot,isFb?'fastboot':(mode==='ssh'?'SSH':(mode==='device'?'ADB':'')))+
    (!isFb&&serial?grpHd('Wear')+grpBox(wearItem(slot,wear)):'')+
    // No Power group here. Every item it held is on the power dot's own menu,
    // which sits in the row next to the state it changes — and the dot is a
    // shorter trip than opening this menu and reading past four groups. The
    // fastboot variant stays, because a watch in the bootloader has no dot
    // (mkstrip only draws one for a mapped codename) and would otherwise have
    // no route to Continue boot at all.
    (isFb?grpHd('Bootloader')+grpBox(grpPowerFb(slot,powered)):'')+
    (!isFb?devOnly(grpHd('Workbench')+grpBox(grpWorkbench(slot,serial,wb,mode,sshIp,draining,noSw,hasWanze))):'')+
    // Ordered by consequence, not by category. Capture (produces a file, changes
    // nothing) sits above the wipes, and the wipes sit LAST — they used to be
    // second of five, so every trip to Workbench dragged the cursor across
    // three ways to destroy the watch.
    grpHd('Capture')+grpBox(grpCapture(slot,serial))+
    `<div class="exgrp-hd dangerhd">wipes the watch</div>`+
    `<div class="exgrp dangerbox">${grpWipe(slot,serial)}</div>`);
}
// Wear is the one menu item that stays a button — pink, the deliberate off-rig
// action, distinct from the plain text links around it.
function wearItem(slot,wear){
  return `<button class="menu-wear${wear?' on':''}" onclick="pulseSelf(this);doWear('${slot}',${wear?0:1});closeMenu()" title="${wear?'wear armed — click to release and free the port':'top up and hold this port so the watch is ready to take off the rig'}">${wear?'Release wear':'Arm wear (hold band)'}</button>`;
}
// Contextual mini-menus reachable from the Stats dots — the same builders as
// the full row menu, scoped to what each dot is about. The power dot opens just
// the Power group; the wearability dot opens Drain test + a Wear button.
// A watch sitting in the BOOTLOADER on a port that is not mapped to any
// codename had no menu at all — the empty row's actions were Onboard and hide.
// That is exactly backwards: a watch that no longer boots far enough to be
// identified is the one that most needs Continue boot, Recovery and a fastboot
// report, and every one of those is addressed by PORT PATH, so they work
// without a mapping. Flash is deliberately absent: it resolves a codename from
// the mapping and cannot run here.
function fbMenuBtn(p,slot){
  if(p.adb!=='fastboot')return '';
  return `<button class="btn" onclick="menuFb(event,'${slot}',${p.power===true})" title="bootloader actions — this port is not mapped, so identify it with Onboard for the full menu">fastboot</button>`;
}
function menuFb(ev,slot,powered){
  openMenu(ev,menuIdent('unmapped port',slot,'fastboot')+
    grpHd('Bootloader')+grpBox(grpPowerFb(slot,powered))+
    grpHd('Capture')+grpBox(mi('info','Fastboot report',`doFbReport('${slot}')`)));
}
function menuPwr(ev,slot,isFb,charging,draining,powered,noSw,codename){
  openMenu(ev,menuIdent(codename,slot,isFb?'fastboot':'')+
    grpHd('Power')+grpBox(isFb?grpPowerFb(slot,powered):grpPower(slot,charging,draining,powered,noSw)));
}
function menuWear(ev,slot,draining,serial,wear,codename){
  openMenu(ev,menuIdent(codename,slot,'')+
    grpHd('Drain test')+grpBox(draining?mi('dr','Stop drain test',`doStopDrain('${slot}')`):mi('dr','Drain test',`doDrain('${slot}')`))+
    (serial?grpHd('Wear')+grpBox(wearItem(slot,wear)):''));
}
// Every message ever shown, newest last, so nothing is unreadable after the
// fact — beroset's "show last error", generalised to every message rather than
// only the last error.
let _msgLog=[];
const MSG_LOG_MAX=200;
function toast(msg){ return _msg(msg,false); }
// Errors do NOT time out. They are the messages worth reading, and the old
// 2.4s fade meant a failing dump had to be re-run to find out why it failed.
function toastErr(msg){ return _msg(msg,true); }
// The overwhelmingly common call shape: one branch is a result, the other a
// failure. Written as a helper rather than `toast(ok?a:b)` so the failure
// branch cannot quietly inherit the auto-fading treatment of the success one.
function toastRes(ok,okMsg,errMsg){ return ok?toast(okMsg):toastErr(errMsg); }
function _msg(msg,isErr){
  const text=String(msg==null?'':msg);
  _msgLog.push({t:Date.now(),text:text,err:!!isErr});
  if(_msgLog.length>MSG_LOG_MAX)_msgLog.shift();
  // Created on first use — every menu action toasts, and a missing element
  // here threw and silently killed the action itself (screenshot bug).
  let box=document.getElementById('toasts');
  if(!box){box=document.createElement('div');box.id='toasts';document.body.appendChild(box);}
  const el=document.createElement('div');
  el.className='tmsg'+(isErr?' err':'');
  const span=document.createElement('span');
  span.textContent=text; el.appendChild(span);
  if(isErr){
    const x=document.createElement('button');
    x.className='tmsg-x'; x.textContent='×';
    x.title='dismiss';
    x.onclick=()=>{el.remove();_msgAllBtn();};
    el.appendChild(x);
  }
  box.appendChild(el);
  // next frame, so the transition runs instead of the element appearing shown
  setTimeout(()=>el.classList.add('show'),10);
  if(!isErr)setTimeout(()=>{el.classList.remove('show');setTimeout(()=>el.remove(),250);},3200);
  _msgAllBtn();
  if(_msgOpen)renderMsgs();
  return el;
}
// One control to clear a pile of errors, shown only when there IS a pile —
// dismissing five failures one at a time is how people learn to dismiss
// without reading, which is the habit this whole feature exists to prevent.
function _msgAllBtn(){
  const box=document.getElementById('toasts');
  const n=box?box.querySelectorAll('.tmsg.err').length:0;
  let b=document.getElementById('tmsgall');
  if(n<2){ if(b)b.remove(); return; }
  if(!b){
    b=document.createElement('button');b.id='tmsgall';b.className='tmsg-all';
    b.onclick=()=>{const bx=document.getElementById('toasts');
      if(bx)bx.querySelectorAll('.tmsg.err').forEach(e=>e.remove());_msgAllBtn();};
    document.body.appendChild(b);
  }
  b.textContent='dismiss '+n+' errors';
}
let _msgOpen=false;
function openMsgs(){
  _msgOpen=true;
  panelShow('msgs');
  renderMsgs();
}
function closeMsgs(){
  _msgOpen=false;
  panelHide('msgs');
}
function renderMsgs(){
  const p=document.getElementById('msgs'); if(!p)return;
  const rows=_msgLog.slice().reverse().map(e=>
    `<div class="msg-row${e.err?' err':''}"><span class="msg-when">${esc(new Date(e.t).toLocaleTimeString())}</span>`+
    `<span class="msg-what">${esc(e.text)}</span></div>`).join('');
  p.innerHTML='<div class="reg-hd"><b>messages</b>'+
    `<span class="dim">${_msgLog.length} this session &middot; newest first</span>`+
    '<a href="#" class="reg-x" onclick="closeMsgs();return false">&times;</a></div>'+
    '<div class="reg-body">'+(rows||'<div class="dim">no messages yet</div>')+'</div>';
}
function doSetTime(s){toast('syncing time…');fetch('/api/watch/'+encodeURIComponent(s)+'/settime',{method:'POST'}).then(()=>toast('time synced from host'));}
function doNotify(s){fetch('/api/watch/'+encodeURIComponent(s)+'/notify',{method:'POST'}).then(r=>r.json()).then(d=>toastRes(d.ok, 'notification sent to watch', 'notify failed'));}
function doScreenshot(s){toast('capturing…');window.open('/api/watch/'+encodeURIComponent(s)+'/screenshot.jpg?t='+Date.now(),'_blank');}
function switchAdb(serial){toast('switching to ADB…');fetch('/api/switch-adb'+(serial?'/'+encodeURIComponent(serial):''),{method:'POST'}).then(r=>r.json()).then(d=>{toastRes(d.ok, 'switching — watch re-enumerating on ADB…', ('Switch to ADB failed — '+(d.error||'unknown')));if(d.ok){ctlSet(serial,'adb',null);setTimeout(refresh,5000);}else flashFail(connPill(serial))});}
function switchSsh(serial){toast('switching to SSH…');fetch('/api/switch-ssh/'+encodeURIComponent(serial),{method:'POST'}).then(r=>r.json()).then(d=>{toastRes(d.ok, 'switching — watch re-enumerating as SSH…', ('Switch to SSH failed — '+(d.error||'unknown')));if(d.ok){ctlSet(serial,'ssh',d.ip);setTimeout(refresh,6000);}else flashFail(connPill(serial))});}
// Keep an open Network tab in sync with a USB-mode switch made from it: the
// mode and assigned IP change immediately, before the watch re-enumerates.
function ctlSet(serial,mode,ip){
  if(ctlSerial!==serial)return;
  ctlMode=mode; if(ip)ctlSshIp=ip;
  if(ctlTab==='net'&&ctlCache[serial])renderControl(ctlCache[serial]);
}
// Install the on-watch wanze probe. It records while the watch sleeps and
// never wakes it, so deploying is safe on a docked watch; the run itself is
// marked with an operation lock, which is what keeps housekeeping off it.
function doWanze(serial,remove){
  if(!serial)return;
  // Removing really removes: the sampler and both unit files come off the
  // watch, so nothing can re-arm on the next boot. The TRACE is kept — it is
  // the only copy of whatever was recorded until it has been harvested, and
  // deleting a measurement as a side effect of removing the tool that made it
  // is exactly the quiet loss this project keeps finding.
  const act=remove?'uninstall':'install';
  toast(remove?'removing wanze\\u2026':'deploying wanze\\u2026');
  fetch('/api/watch/'+encodeURIComponent(serial)+'/wanze/'+act,{method:'POST'})
    .then(r=>r.json()).then(d=>{
      toastRes(d.ok, (remove?'wanze removed from the watch — its trace is kept until harvested'
                        :'wanze deployed — it records on its own, without waking the watch'), (d.error||('wanze '+(remove?'removal':'deploy')+' failed')));
      refresh();})
    .catch(()=>toastErr('wanze '+(remove?'removal':'deploy')+' failed'));
}
function doDiag(c){toast('collecting diagnostics…');fetch('/api/diagnostics/'+_api(c),{method:'POST'}).then(r=>r.json()).then(d=>{
  if(d.name){
    toast(d.ok?'diagnostics ready — downloading':'diagnostics partial — downloading what we have');
    const a=document.createElement('a');a.href='/api/diagnostics/download/'+encodeURIComponent(d.name);
    a.download=d.name;document.body.appendChild(a);a.click();a.remove();
  }else{toastErr(d.error||'diagnostics failed');}
}).catch(()=>toastErr('diagnostics failed'));}
function doFbReport(c){toast('reading bootloader…');fetch('/api/fbreport/'+_api(c),{method:'POST'}).then(r=>r.json()).then(d=>{
  if(d.name){
    toast('fastboot report ('+d.lines+' lines) — downloading');
    const a=document.createElement('a');a.href='/api/diagnostics/download/'+encodeURIComponent(d.name);
    a.download=d.name;document.body.appendChild(a);a.click();a.remove();
  }else{toastErr(d.error||'fastboot report failed');}
}).catch(()=>toastErr('fastboot report failed'));}
function doBackup(c){toast('backing up…');fetch('/api/backup/'+_api(c),{method:'POST'}).then(r=>r.json()).then(d=>toastRes(d.ok, 'backup saved', 'backup incomplete — see log')).catch(()=>toastErr('backup failed'));}
function doRestore(c){if(!confirm('Restore backed-up data onto this watch?\\nOverwrites its current settings + WiFi credentials with the last backup.'))return;toast('restoring…');fetch('/api/restore/'+_api(c),{method:'POST'}).then(r=>r.json()).then(d=>toastRes(d.ok, 'restore done — reconnecting WiFi', (d.error||'restore incomplete — see log'))).catch(()=>toastErr('restore failed'));}
// doDump is defined above (the real implementation). Restore-from-dump is
// still a disabled, not-yet-implemented menu item, so it keeps its stub.
function doRestoreDump(s){}
// One floating window at a time, each persisting until a click lands OUTSIDE
// it. Handled on mousedown in the CAPTURE phase, so it runs before any
// trigger's onclick: the very click that opens a new window first closes
// whatever it landed outside of. This one check gives both behaviours — the
// outside-click close and mutual exclusivity — so openers need do nothing, and
// there is no hover-close to make a window vanish when the pointer drifts off.
document.addEventListener('mousedown',e=>{
  const overlays=[['cc',closeControl],['menu',closeMenu],['wimg',closeWatchImg]];
  for(const [id,close] of overlays){
    const el=document.getElementById(id);
    if(el&&el.style.display==='block'&&!el.contains(e.target))close();
  }
},true);
function showBackendError(msg){
  // Split mode: the page is served but the backend RPC failed, so status.get
  // came back as an {ok:false,error} envelope with no hubs. Keep the last table
  // on screen (don't blank it) and say clearly that it's stale.
  const b=document.getElementById('berr');
  if(b)b.innerHTML='backend unreachable &mdash; showing last known state <span class="dim">'+esc(msg||'')+'</span>';
  document.getElementById('ts').textContent='stale (backend down)';
}
function clearBackendError(){const b=document.getElementById('berr');if(b&&b.innerHTML)b.innerHTML='';}
// One status request at a time, and never a silent pile-up.
//
// The page polls every 3s; a status build on a busy rig can take longer than
// that, so the old bare fetch() started a new request before the previous one
// answered and the overlap grew without bound. After the laptop slept or the
// screen locked, the requests issued across the gap never settled, the page
// sat on stale rows looking dead, and only F5 brought it back -- which then
// queued behind the backlog and took its own ten seconds.
//
// Requests COALESCE rather than drop: 38 call sites ask for a refresh after
// an action, and silently skipping one would leave the row that the user just
// changed showing its old state. A request arriving while one is in flight
// sets a flag and runs once, after.
let _rqCtl=null,_rqAgain=false;
function refresh(){
  if(_rqCtl){_rqAgain=true;return;}
  // An abort timer, because the in-flight guard must never become the thing
  // that wedges the page. A fetch interrupted by a suspend can stay unsettled
  // indefinitely, and without this the flag would stay set for ever -- the
  // exact symptom being fixed, reintroduced by its own fix.
  const ctl=new AbortController();_rqCtl=ctl;
  const kill=setTimeout(()=>ctl.abort(),15000);
  fetch('/api/status',{signal:ctl.signal}).then(r=>r.json()).then(d=>{
    if(d&&d.error&&!d.hubs){showBackendError(d.error);return;}
    clearBackendError();
    render(d);document.getElementById('ts').textContent='updated '+new Date().toLocaleTimeString();renderSlots(d.slots);if(d.version)document.getElementById('ver').textContent='v'+d.version
  }).catch(()=>{document.getElementById('ts').textContent='connection error'})
    .finally(()=>{
      clearTimeout(kill);
      if(_rqCtl===ctl)_rqCtl=null;
      if(_rqAgain&&!_rqCtl){_rqAgain=false;refresh();}
    });
}
// A hidden tab asks the rig for nothing. The browser throttles its timers
// anyway, so the poll was already unreliable there; this makes it deliberate
// and spares a rig that is slow precisely when somebody is working it.
function _tick(){if(!document.hidden)refresh();}
// Coming back is the moment the user expects live data, and the moment the
// connection from before the sleep is most likely dead. Drop whatever was in
// flight and ask again rather than waiting out the interval.
document.addEventListener('visibilitychange',()=>{
  if(document.hidden)return;
  if(_rqCtl){_rqCtl.abort();_rqCtl=null;}
  _rqAgain=false;
  refresh();
});
function _api(s){return s.replace(':','/');}
function _pwrFlash(c){
  const r=document.getElementById('wr-'+c);
  if(!r)return;
  r.classList.add('pwr-warn');
  setTimeout(()=>{r.classList.remove('pwr-warn');refresh();},3800);
}
function doPoweroff(c){
  fetch('/api/poweroff/'+_api(c),{method:'POST'}).then(rr=>rr.json()).then(d=>{
    // adb_shutdown false = the watch never got the command (it keeps
    // running on battery even though the port is now off) — flag it.
    if(d.confirmed===false||d.adb_shutdown===false)_pwrFlash(c);
    else setTimeout(refresh,4000);
  });
}
function doReboot(c){
  fetch('/api/reboot/'+_api(c),{method:'POST'}).then(()=>setTimeout(refresh,3000));
}
function doBootloader(c){
  fetch('/api/bootloader/'+_api(c),{method:'POST'}).then(()=>setTimeout(refresh,3000));
}
function doRecovery(c){
  fetch('/api/recovery/'+_api(c),{method:'POST'}).then(()=>setTimeout(refresh,4000));
}
function doContinue(c){
  // Resuming the boot chain takes the watch all the way to the OS, so give
  // adb time to come up before re-reading rather than showing a bare gap.
  fetch('/api/continue/'+_api(c),{method:'POST'}).then(()=>{
    [3000,15000,30000].forEach(t=>setTimeout(refresh,t));
  });
}
function doCy(c){
  const r=document.getElementById('wr-'+c);
  // Never disable the power toggle (.tgl): a slow or failed PPPS cycle must not
  // leave the port un-switchable — you can always still power it off/on.
  if(r)r.querySelectorAll('button:not(.tgl)').forEach(b=>b.disabled=true);
  toast('power-cycling — testing port switching…');
  fetch('/api/cycle/'+_api(c),{method:'POST'}).then(rr=>rr.json()).then(d=>{
    if(d.smart===true)toast('port switches power (smart ✓)');
    else if(d.smart===false)toast('port does NOT cut power (not smart)');
    else if(d.ok)toast('power-cycled — smart still unverified');
    else toastErr(d.error||'cycle failed');
    setTimeout(refresh,2500);
  }).catch(()=>setTimeout(refresh,2500));
}
function doCharge(c){
  const r=document.getElementById('wr-'+c);
  if(r)r.querySelectorAll('button').forEach(b=>b.disabled=true);
  fetch('/api/charge/'+_api(c),{method:'POST'}).then(rr=>rr.json()).then(d=>{
    // Server state (charging_active + pct/target or end_ts) drives the row;
    // wait out the status cache before re-rendering.
    if(d.ok)setTimeout(refresh,2200);
    else{if(r)r.querySelectorAll('button').forEach(b=>b.disabled=false);}
  });
}
function tickCountdown(){
  countdownRunning=true;
  const now=Date.now();let any=false;
  Object.keys(chargeEnd).forEach(c=>{
    const rem=Math.max(0,Math.round((chargeEnd[c]-now)/1000));
    const cell=document.getElementById('bat-'+c);
    if(!cell)return;
    if(rem>0){
      any=true;
      const m=Math.floor(rem/60),s=rem%60;
      // Update the countdown INSIDE the existing pill. Overwriting the whole
      // cell replaced the pill with a bare span once per second, so the
      // battery control was unclickable during exactly the operation you would
      // want to interrupt — and it re-created the node under any open menu
      // anchored to it. Fall back to writing the cell only if the pill is not
      // there yet (the first tick can beat the render).
      const t=cell.querySelector('.ctdn');
      if(t)t.textContent=`${m}m${String(s).padStart(2,'0')}s`;
      else cell.innerHTML=`<span class="cbadge bat warn"><span class="ctdn">${m}m${String(s).padStart(2,'0')}s</span></span>`;
    }else{delete chargeEnd[c];refresh();}
  });
  if(any){setTimeout(tickCountdown,1000);}else{countdownRunning=false;}
}
function doStopCharge(c){
  fetch('/api/charge/stop/'+_api(c),{method:'POST'}).then(()=>refresh());
}
function fmtDur(h){
  if(h<1)return Math.round(h*60)+'m';
  const d=Math.floor(h/24),hh=Math.floor(h%24);
  return d>0?`${d}d ${hh}h`:`${hh}h`;
}
function doDrain(c){
  fetch('/api/drain/'+_api(c),{method:'POST'}).then(()=>refresh());
}
let histShown=false;
function toggleHistory(){
  const el=document.getElementById('hist');
  histShown=!histShown;
  const l=document.getElementById('histlink');
  if(l)l.classList.toggle('on',histShown);
  if(!histShown){el.style.display='none';return;}
  el.style.display='block';
  el.innerHTML='<p class="dim" style="margin-top:14px">loading&hellip;</p>';
  fetch('/api/drain/history').then(r=>r.json()).then(d=>{
    if(!d.tests.length){
      el.innerHTML='<p class="dim" style="margin-top:14px">No drain tests recorded yet &mdash; results land here after the first Drain test finishes.</p>';
      return;
    }
    const wh=d.wearable_min_hours||24;
    const rows=d.tests.map(t=>{
      const dur=(t.end_ts&&t.start_ts&&t.end_ts>t.start_ts)?fmtDur((t.end_ts-t.start_ts)/3600):'&mdash;';
      const rate=t.rate!=null?t.rate.toFixed(2)+'%/h':'&mdash;';
      const estH=(t.rate!=null&&t.rate>0)?85/t.rate:null;
      const est=estH!=null?'~'+fmtDur(estH):'&mdash;';
      const verdict=estH==null?'<span class="dim">&mdash;</span>'
        :estH>=wh?'<span class="on">wearable</span>'
        :'<span class="err">swap candidate</span>';
      const dt=t.start_ts?new Date(t.start_ts*1000).toLocaleString([],{dateStyle:'medium',timeStyle:'short'}):'&mdash;';
      return `<tr><td><b>${esc(t.codename)}</b></td><td class="dim">${dt}</td>`+
        `<td>${t.start_pct}% &rarr; ${t.end_pct!=null?t.end_pct+'%':'?'}</td>`+
        `<td class="dim">${dur}</td><td>${rate}</td><td class="dim">${est}</td>`+
        `<td>${verdict}</td>`+
        `<td class="dim">${t.stopped?'stopped':'done'} (${t.samples} samples)</td></tr>`;
    }).join('');
    el.innerHTML=
      `<h1 style="font-size:15px;margin:24px 0 4px">drain test history</h1>`+
      `<p class="meta">standby drain per test &mdash; a rising rate across months means battery wear; `+
      `wearable = holds &ge;${wh}h standby (wearable_min_hours)</p>`+
      `<table><thead><tr><th>Watch</th><th>Date</th><th>Charge</th><th>Duration</th>`+
      `<th>Rate</th><th>Est. 100&rarr;15%</th><th>Verdict</th><th>Result</th></tr></thead><tbody>${rows}</tbody></table>`;
  });
}
function doStopDrain(c){
  fetch('/api/drain/stop/'+_api(c),{method:'POST'}).then(()=>refresh());
}
function toggleShowHidden(){
  showHidden=!showHidden;
  const l=document.getElementById('hidlink');
  if(l)l.classList.toggle('on',showHidden);
  refresh();
}
let usbPref='adb';   // fleet USB-mode preference, mirrored from status
function paintMode(){
  const l=document.getElementById('modelink');
  if(l){l.textContent=isDev()?'developer':'user';l.classList.toggle('usermode',!isDev());}
  paintDevLinks();
}
// The status row's developer-only entries. Both instrument the fleet rather
// than operate it: a drain test is a measurement rig user mode does not
// expose at all (its dot is hidden too), and a BT scan is the Orbit port's
// first rung, not a way to use a watch.
// Hiding the drain-history LINK is not enough on its own — the table it
// toggles is a sibling that stays open if it was already showing, which would
// leave user mode displaying the very thing the link was removed for.
function paintDevLinks(){
  const dev=isDev();
  ['histlink','btlink'].forEach(id=>{
    const e=document.getElementById(id);
    if(e)e.style.display=dev?'':'none';
  });
  if(!dev&&typeof histShown!=='undefined'&&histShown)toggleHistory();
}
function toggleUsbPref(){
  const next=usbPref==='ssh'?'adb':'ssh';
  fetch('/api/usb-preference/'+next,{method:'POST'}).then(()=>refresh());
}
function doHidePort(c){
  fetch('/api/hide/'+_api(c),{method:'POST'}).then(()=>refresh());
}
function doHideHub(loc){
  fetch('/api/hide-hub/'+loc,{method:'POST'}).then(()=>refresh());
}
function doRenameHub(prefix,cur){
  const name=prompt('Name for hub at '+prefix+' (blank to clear):',cur||'');
  if(name===null)return;
  fetch('/api/rename-hub/'+encodeURIComponent(prefix)+'?name='+encodeURIComponent(name),{method:'POST'}).then(()=>refresh());
}
function doWb(c){
  fetch('/api/workbench/'+_api(c),{method:'POST'}).then(()=>setTimeout(refresh,2200));
}
function doWear(c,on){
  toast(on?'wear armed — topping up, port held':'wear released — port freed');
  const url=on?('/api/wear/on/'+_api(c)):('/api/wear/off/'+_api(c));
  fetch(url,{method:'POST'}).then(()=>setTimeout(refresh,1500));
}
function doStopWb(c){
  fetch('/api/workbench/stop/'+_api(c),{method:'POST'}).then(()=>setTimeout(refresh,2200));
}
function doFl(c,channel){
  if(srcs[c])return;
  const box=document.getElementById('log-'+c);
  if(!box)return;
  box.textContent='';box.classList.add('show');
  const r=document.getElementById('wr-'+c);
  if(r)r.querySelectorAll('button').forEach(b=>b.disabled=true);
  const es=new EventSource('/api/flash/'+_api(c)+(channel?('?channel='+encodeURIComponent(channel)):''));
  srcs[c]=es;
  es.onmessage=ev=>{box.textContent+=ev.data+'\\n';box.scrollTop=box.scrollHeight};
  es.addEventListener('done',()=>{box.textContent+='\\n\\u2500\\u2500 done \\u2500\\u2500\\n';box.scrollTop=box.scrollHeight;es.close();delete srcs[c];refresh()});
  es.onerror=()=>{box.textContent+='\\n\\u2500\\u2500 connection lost \\u2500\\u2500\\n';es.close();delete srcs[c];refresh()};
}
function sweepSkip(){
  fetch('/api/onboard-sweep/skip',{method:'POST'}).then(r=>r.json())
    .then(d=>toastRes(d.ok, 'skipping port…', (d.error||'skip failed')))
    .catch(()=>toastErr('skip failed'));
}
function doRemap(c){
  // Clicking while it's already onboarding STOPS it — onboarding never gives up
  // on its own, only the user ends the attempt.
  if(srcs[c]){
    srcs[c]._stop=true;srcs[c].close();delete srcs[c];
    refreshing.delete(c);delete onboardStart[c];
    toast('onboarding '+c+' stopped');
    if(lastData)render(lastData);refresh();
    return;
  }
  toast('onboarding '+c+'\\u2026');                     // instant, render-independent feedback
  const box=document.getElementById('log-'+c);
  if(box){box.textContent='';box.classList.add('show');}
  refreshing.add(c);                                   // pulse the row while it re-identifies
  onboardStart[c]={t0:Date.now(),dur:ONBOARD_SECS};    // start the timed fill + blink
  if(lastData)render(lastData);                        // paint the onboarding state INSTANTLY
  _openOnboard(c);
}
// One backend onboard attempt (power on → boot window → identify). If it finds
// nothing and the user hasn't stopped it, we re-open — so onboarding keeps
// looking indefinitely (slow boot / flat-battery pre-charge) until a watch
// enumerates or the user clicks to stop.
function _openOnboard(c){
  const box=document.getElementById('log-'+c);
  const es=new EventSource('/api/remap/'+_api(c));
  es._found=false;srcs[c]=es;
  es.onmessage=ev=>{
    if(/^Mapped /.test(ev.data))es._found=true;
    if(box){box.textContent+=ev.data+'\\n';box.scrollTop=box.scrollHeight}
  };
  es.addEventListener('done',()=>{
    es.close();
    if(es._found){                                     // success → finish
      if(box){box.textContent+='\\n\\u2500\\u2500 onboarded \\u2500\\u2500\\n';box.scrollTop=box.scrollHeight}
      delete srcs[c];refreshing.delete(c);delete onboardStart[c];
      toast(c+' onboarded');setTimeout(refresh,800);
    }else if(onboardStart[c]&&!es._stop){              // still looking → try again
      delete srcs[c];setTimeout(()=>{if(onboardStart[c])_openOnboard(c)},1500);
    }else{                                             // stopped mid-attempt
      delete srcs[c];refreshing.delete(c);delete onboardStart[c];refresh();
    }
  });
  es.onerror=()=>{
    es.close();delete srcs[c];
    if(onboardStart[c]&&!es._stop){                    // reconnect and keep looking
      if(box){box.textContent+='\\n\\u2500\\u2500 reconnecting\\u2026 \\u2500\\u2500\\n'}
      setTimeout(()=>{if(onboardStart[c])_openOnboard(c)},2000);
    }else{refreshing.delete(c);refresh();}
  };
}
// Seeded starfield (mulberry32 PRNG → same field every load), painted once into
// the fixed backdrop. Ported from moWerk's Depth Drift generator: 150 stars,
// size/opacity/drift-speed by depth for parallax.
function seedStars(){
  const seed=33,density=1,speed=1;
  let a=seed>>>0;
  const rng=()=>{a|=0;a=a+0x6D2B79F5|0;let t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return ((t^t>>>14)>>>0)/4294967296;};
  const pal=()=>{const t=rng();return t<0.08?'#e3b341':t<0.26?'#539bf5':t<0.6?'#8b96a5':'#5b6470';};
  const chars=['·','·','⋆','˚','.','✦'];
  // Count scales with viewport AREA so the density is constant regardless of
  // screen size (a fixed count spread over a full page reads far too sparse).
  const area=(typeof window!=='undefined'&&window.innerWidth)?window.innerWidth*window.innerHeight:1e6;
  const N=Math.round(area/2125*density);let html='';
  for(let i=0;i<N;i++){
    const x=(rng()*100).toFixed(2),y=(rng()*100).toFixed(2),depth=rng();
    const ch=chars[Math.floor(rng()*chars.length)],c=pal();
    const fs=(7.8+depth*9.6).toFixed(1),o=Math.min(1,0.3+depth*0.72).toFixed(2);
    const an='drift '+((28+(1-depth)*45)/speed).toFixed(0)+'s ease-in-out '+(rng()*10).toFixed(1)+'s infinite alternate';
    html+=`<span style="left:${x}%;top:${y}%;font-size:${fs}px;color:${c};opacity:${o};animation:${an}">${ch}</span>`;
  }
  const el=document.getElementById('stars');if(el)el.innerHTML=html;
}
seedStars();
// 3s poll (was 15s, a uhubctl-era relic): sysfs builds are a few hundred
// ms and the server caps rebuilds at one per 2s across every tab — except
// when its topology fingerprint sees a device appear/vanish, which busts
// the cache instantly. Enumeration changes land in ~1.5-3s.
paintMode();
refresh();setInterval(_tick,3000);
</script>
</body>
</html>
"""


