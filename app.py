import os, re, uuid, sqlite3, secrets, time, json, base64, threading, urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from flask import Flask, request, jsonify, Response
from werkzeug.security import generate_password_hash, check_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
def _pick_db_path():
    # Use DB_PATH if set. Otherwise use the app folder, falling back to /tmp when the folder is read-only (e.g. on Heroku).
    env = os.environ.get('DB_PATH')
    if env:
        return env
    local = os.path.join(BASE, 'dashboard.db')
    try:
        with open(local, 'a'):
            pass
        return local
    except OSError:
        return os.path.join('/tmp', 'dashboard.db')

DB_PATH = _pick_db_path()
SESSION_SECONDS = 2 * 60 * 60
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 200 * 1024 * 1024

UNITS = ['Hour', 'Day', 'Month', 'Year', 'Lifetime']
USD_LKR_RATE = 350                      # fixed display rate: $1 = Rs 350
SL_TZ = timezone(timedelta(hours=5, minutes=30))   # Sri Lanka time (no DST)
LAST_SEEN = {}                          # name -> unix time of last activity (for "online now")
AWAY_SECONDS = 15 * 60                  # coming back after this long counts as "online again"
ONLINE_SECONDS = 3 * 60                 # seen within this long = online now
DEFAULT_ADMIN_USER = 'ShadowXcheatZz'
DEFAULT_ADMIN_PASS_HASH = 'scrypt:32768:8:1$ytqB0bcD1xPR0h7B$e3a7b965a93336ad98c1cd807ee87e7d4849b26a3b9ed9c71edabf4c36bd746b820030bed5216cb371ffd6e05ef39d18f105016ccd2f05c8c104683d31b7ac14'

INDEX_HTML = r'''<!doctype html>
<html lang="en">
<head><link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="#7c3aed"><link rel="apple-touch-icon" href="/app-icon-192.png">
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ShadowXcheatZz | Reseller Portal</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Rajdhani:wght@400;500;600;700&display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Orbitron:wght@700;800&display=swap" rel="stylesheet">
<style>
:root{--bg:#0a0614;--panel:#120b22;--line:#2a1c4a;--txt:#ece8ff;--mut:#8f84b4;--acc:#8b5cf6;--acc2:#a78bfa;--red:#ff3b5c;--ok:#22c55e;--ease:cubic-bezier(.2,.8,.2,1)}
*{box-sizing:border-box}
html,body{overflow-x:hidden;width:100%;max-width:100%;margin:0;background:radial-gradient(ellipse at 50% -10%,#24124a 0%,var(--bg) 55%) fixed;color:var(--txt);font-family:Roboto,"Segoe UI",system-ui,-apple-system,sans-serif;font-size:14px;line-height:1.45;min-height:100%}
.hidden{display:none!important}
h1{font-size:18px;margin:0;font-weight:700}
h2{font-size:15px;margin:0 0 12px;font-weight:600}
.eyebrow{font-size:10px;letter-spacing:2px;color:var(--mut);text-transform:uppercase}
.muted{color:var(--mut);font-size:12px}
.mono{font-family:ui-monospace,Consolas,monospace;font-size:13px;word-break:break-all}
.empty{text-align:center;color:var(--mut);padding:14px}

/* login */
.login-screen{position:fixed;inset:0;display:grid;place-items:center;padding:18px;z-index:20;transition:opacity .35s var(--ease)}
.login-screen.leaving{opacity:0}
.login-card{width:100%;max-width:340px;background:linear-gradient(180deg,#170e2e,#0e0820);border:1px solid var(--line);border-radius:18px;padding:26px 22px;box-shadow:0 0 40px rgba(139,92,246,.18);animation:cardFade .4s ease}
.login-card .field{margin-top:12px}
.login-hint{text-align:center;margin-top:16px;font-size:12px;color:#fff;font-weight:600}
.login-loading{display:none;align-items:center;justify-content:center;gap:9px;margin:14px auto 0;color:#c9a8ff;font-size:12px;letter-spacing:1px}.login-loading.show{display:flex}.login-spinner{width:16px;height:16px;border:2px solid rgba(190,145,255,.25);border-top-color:#c47bff;border-right-color:#ffad55;border-radius:50%;animation:loginSpin .7s linear infinite;flex:0 0 auto}
.hg-row{display:flex;align-items:center;gap:12px;margin:16px 0;padding:14px;border:1px solid rgba(139,92,246,.35);border-radius:12px;cursor:pointer;color:#efe9ff;font-weight:600}
.hg-row input{width:22px;height:22px;margin:0;accent-color:var(--acc);flex:0 0 auto}
.hg-loading{display:flex;align-items:center;justify-content:center;gap:10px;color:#c9a8ff;padding:24px 0;font-size:14px;letter-spacing:1px}
.welcome-splash{position:fixed;inset:0;z-index:60;display:flex;align-items:center;justify-content:center;width:100%;max-width:100vw;min-height:100vh;min-height:100dvh;height:100%;padding:24px max(18px,env(safe-area-inset-right)) 24px max(18px,env(safe-area-inset-left));overflow:hidden;box-sizing:border-box;background:radial-gradient(circle at 50% 40%,#1b1033,#07050d 70%);transition:opacity .45s ease}
.welcome-splash.out{opacity:0;pointer-events:none}
.ws-inner{text-align:center;width:100%;max-width:420px;min-width:0;margin:0 auto;box-sizing:border-box}
.ws-logo{font-weight:800;letter-spacing:clamp(1.5px,1vw,3px);color:#c9a8ff;font-size:clamp(11px,3.5vw,14px);overflow-wrap:anywhere}
.ws-name{margin:12px 0 18px;font-size:clamp(18px,5.5vw,22px);font-weight:700;color:#fff;max-width:100%;overflow-wrap:anywhere;word-break:break-word;line-height:1.25}
@media(max-width:480px){.login-screen{padding:16px;min-height:100vh;min-height:100dvh}.login-card{max-width:100%;padding:22px 18px}.welcome-splash{min-height:100dvh}}
.ws-bar{width:180px;height:4px;border-radius:4px;background:rgba(255,255,255,.12);overflow:hidden;margin:0 auto}
.ws-bar span{display:block;height:100%;width:0;background:linear-gradient(90deg,var(--acc),#ffad55);animation:wsBar 1.2s ease forwards}
@keyframes wsIn{from{opacity:0;transform:translateY(10px) scale(.97)}to{opacity:1;transform:none}}
@keyframes wsBar{to{width:100%}}
@keyframes cardFade{from{opacity:0}to{opacity:1}}
.login-card .btn:hover,.login-card .btn:active,.login-card button:hover,.login-card button:active{transform:none!important}
.vps-tabs{display:flex;gap:8px;margin:12px 0;flex-wrap:wrap}
.vps-tab{flex:1;min-width:110px;padding:10px;border-radius:12px;border:1px solid var(--line);background:transparent;color:#efe9ff;font-weight:700;cursor:pointer}
.vps-tab.active{background:linear-gradient(90deg,#7c3aed,#a855f7);border-color:transparent}
.vps-grid{display:grid;grid-template-columns:1fr;gap:12px}
@media(min-width:720px){.vps-grid{grid-template-columns:1fr 1fr}}
.vps-card{border:1px solid var(--line);border-radius:16px;padding:16px;background:linear-gradient(180deg,#140c26,#0c0716)}
.vps-top{display:flex;justify-content:space-between;align-items:center}
.vps-price{font-size:28px;font-weight:800;margin:8px 0}
.vps-price small{font-size:13px;color:#a79bc4;font-weight:500}
.vps-specs{list-style:none;padding:0;margin:0 0 14px;color:#cfc6e6;font-size:14px;line-height:1.9}
.vps-pill{display:inline-block;padding:6px 12px;border-radius:999px;font-size:12px;font-weight:700}
.vps-pill.pend{background:rgba(250,204,21,.15);color:#fde047}
.vps-pill.off{background:rgba(148,163,184,.15);color:#cbd5e1}
.vps-pill.rej{background:rgba(239,68,68,.15);color:#fca5a5}
.ffg-status{display:inline-flex;align-items:center;gap:7px;font-weight:700}.ffg-dot{width:9px;height:9px;border-radius:50%;display:inline-block;background:#ef4444;box-shadow:0 0 9px currentColor}.ffg-dot.online{background:#22c55e;color:#22c55e}.ffg-dot.offline{background:#ef4444;color:#ef4444}.ffg-log{padding:10px 0;border-bottom:1px solid var(--line)}
.vps-active{width:100%;padding:12px;border-radius:12px;border:0;background:linear-gradient(90deg,#16a34a,#22c55e);color:#fff;font-weight:800;letter-spacing:.3px;cursor:default}
.vps-cred{font-size:14px;margin:6px 0;color:#e9e3ff}
.vps-total{font-size:16px;margin:12px 0}
.vps-row{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 0;border-bottom:1px solid var(--line);font-size:14px}
.vps-head{margin:6px 0 14px}
.vps-kicker{display:inline-block;padding:6px 12px;border-radius:999px;background:rgba(59,130,246,.15);color:#60a5fa;font-size:12px;font-weight:700}
.vps-wallet{margin-top:10px;display:inline-block;padding:8px 14px;border-radius:12px;border:1px solid rgba(34,197,94,.4);color:#4ade80;font-weight:700}
.vps-step{display:flex;gap:12px;align-items:flex-start;margin-bottom:12px}
.vps-num{width:30px;height:30px;border-radius:10px;display:grid;place-items:center;background:rgba(59,130,246,.2);color:#60a5fa;font-weight:800;flex:0 0 auto}
.vps-slots{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.vps-slot{display:flex;flex-direction:column;align-items:center;padding:14px 8px;border-radius:14px;border:1px solid var(--line);background:#0d1220;color:#cbd5e1;cursor:pointer}
.vps-slot b{font-size:22px;color:#fff}
.vps-slot span{font-size:12px}
.vps-slot.on{border-color:#3b82f6;background:rgba(59,130,246,.15);color:#93c5fd}
.vps-ramopt{display:block;width:100%;text-align:left;padding:14px;border-radius:14px;border:1px solid var(--line);background:#0d1220;color:#e5e7eb;cursor:pointer;margin-bottom:10px}
.vps-ramopt.on{border-color:#3b82f6;background:rgba(59,130,246,.12)}
.vps-ramopt b{display:block;margin:6px 0}
.vps-tag{font-size:11px;font-weight:800;padding:3px 8px;border-radius:6px;background:rgba(34,197,94,.15);color:#4ade80}
.vps-ramopt .vps-price{font-size:18px;font-weight:700;margin:0}
.vps-ramopt .vps-price small{font-size:12px;color:#94a3b8}
.vps-summary h3{margin:0 0 10px}
.vps-total-big{display:flex;justify-content:space-between;align-items:center;margin:14px 0 8px;font-size:18px}
.vps-total-big b{font-family:monospace;color:#60a5fa;font-size:22px}
.vps-fine{font-size:12px;text-align:center;margin-top:10px}
.vps-addrow{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:12px 0}
@keyframes loginSpin{to{transform:rotate(360deg)}}.login-card button:disabled{opacity:.78;cursor:wait;transform:none}
@keyframes cardIn{from{opacity:0;transform:none}to{opacity:1;transform:none}}

/* app shell */
.app{min-height:100vh}
.app.entering{animation:appIn .55s var(--ease)}
@keyframes appIn{from{opacity:0;transform:none}to{opacity:1;transform:none}}
.wrap{max-width:1000px;margin:0 auto;padding:12px 14px 40px}
header{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:10px 0 14px;border-bottom:1px solid var(--line);margin-bottom:12px}
.brand{font-size:16px;font-weight:700}
.brand span{color:var(--acc)}
.headright{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.settings-trigger{width:42px;height:42px;display:grid;place-items:center;border:1px solid var(--line);border-radius:12px;background:linear-gradient(145deg,#1b1032,#0c0719);color:#c4a7ff;font-size:23px;cursor:pointer;box-shadow:0 5px 16px rgba(0,0,0,.25);transition:transform .18s var(--ease),border-color .2s,background .2s}
.settings-trigger:hover{transform:translateY(-1px);border-color:var(--acc);background:linear-gradient(145deg,#29164a,#120b22)}
.settings-trigger:active{transform:scale(.95)}
.pill{font-size:12px;border:1px solid var(--line);background:#0c0719;border-radius:999px;padding:6px 12px;color:var(--mut)}
.pill b{color:var(--txt)}
footer{text-align:center;color:#5b5080;font-size:11px;letter-spacing:1.5px;margin-top:24px}

/* nav */
#nav{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px}
#nav button{font:inherit;font-size:12px;font-weight:600;letter-spacing:.5px;padding:8px 13px;border-radius:10px;border:1px solid var(--line);background:#0c0719;color:var(--mut);cursor:pointer}
#nav button.active{background:linear-gradient(135deg,var(--acc),var(--acc2));border-color:transparent;color:#fff;box-shadow:0 6px 18px rgba(139,92,246,.35)}
#nav button:hover:not(.active){color:var(--txt);border-color:#3d2a66}

.settings-backdrop{display:none;position:fixed;inset:0;background:rgba(0,0,0,.62);z-index:70;backdrop-filter:blur(3px)}
.settings-backdrop.open{display:block}
.settings-menu{display:block;position:fixed;z-index:71;left:0;top:0;bottom:0;width:min(310px,86vw);overflow-y:auto;padding:18px 14px 28px;background:linear-gradient(180deg,#170e2e,#090611);border-right:1px solid var(--line);box-shadow:18px 0 50px rgba(0,0,0,.55);transform:translateX(-105%);transition:transform .28s var(--ease);visibility:hidden}
.settings-menu.open{transform:translateX(0);visibility:visible}
.settings-menu button{display:block;width:100%;font:inherit;font-size:13px;font-weight:600;padding:11px 12px;margin:6px 0;border:1px solid var(--line);border-radius:10px;color:var(--mut);background:#120b22;cursor:pointer;text-align:left}
.settings-menu button.active{background:linear-gradient(135deg,var(--acc),var(--acc2));color:#fff;border-color:transparent}
.drawer-title{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:5px 2px 14px;margin-bottom:10px;border-bottom:1px solid var(--line)}
.drawer-title b{font-size:15px}.drawer-section{font-size:10px;letter-spacing:1.6px;color:var(--mut);text-transform:uppercase;margin:16px 4px 6px}
.drawer-actions{display:grid;grid-template-columns:1fr 1fr;gap:7px;margin-top:8px}.drawer-actions .btn{width:100%}
.proof-image{display:block;max-width:100%;max-height:65vh;margin:10px auto;border-radius:12px}
.ticket{border:1px solid var(--line);background:#0c0719;border-radius:12px;padding:12px;margin:10px 0}
.ticket-message{padding:8px 10px;margin:7px 0;border-left:2px solid var(--acc);background:#120b22;border-radius:7px}
.ticket-message small{color:var(--mut)}
.download-item{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding:12px 0;border-bottom:1px solid #1d1338}
/* pages + panels */
.page{display:none}
.page.active{display:block;animation:pageIn .45s var(--ease)}
@keyframes pageIn{from{opacity:0;transform:none}to{opacity:1;transform:none}}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px}
.panel{background:linear-gradient(180deg,#140c26,#0d0719);border:1px solid var(--line);border-radius:16px;padding:16px;margin-bottom:12px;transition:transform .3s var(--ease),box-shadow .3s var(--ease),border-color .3s}
.panel:hover{border-color:#3d2a66;box-shadow:0 12px 28px rgba(0,0,0,.4)}
.grid .panel{margin-bottom:0}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:12px}
.stat{background:#0d0719;border:1px solid var(--line);border-radius:14px;padding:12px}
.stat small{display:block;color:var(--mut);font-size:11px;text-transform:uppercase;letter-spacing:1px}
.stat strong{display:block;font-size:20px;margin-top:4px;color:#fff}
.notice{background:#0c0719;border:1px dashed #3d2a66;border-radius:12px;padding:10px 12px;font-size:12px;color:var(--mut);margin:10px 0}

/* forms */
.field{margin-bottom:10px}
.field label{display:block;font-size:12px;color:var(--mut);margin-bottom:5px}
input,select,textarea{width:100%;font:inherit;font-size:14px;color:var(--txt);background:#05030b;border:1px solid var(--line);border-radius:10px;padding:10px 12px;outline:none;transition:border-color .25s,box-shadow .25s}
input:focus,select:focus,textarea:focus{border-color:var(--acc);box-shadow:0 0 0 3px rgba(139,92,246,.2)}
textarea{min-height:90px;font-family:ui-monospace,Consolas,monospace;font-size:13px}

/* buttons */
.btn{position:relative;overflow:hidden;font:inherit;font-size:13px;font-weight:600;padding:9px 14px;border-radius:10px;border:1px solid var(--line);background:#0c0719;color:var(--txt);cursor:pointer;transition:transform .18s var(--ease),box-shadow .25s var(--ease),filter .25s}
.btn:hover{transform:translateY(-1px);filter:brightness(1.1)}
.btn:active{transform:scale(.97)}
.btn.primary{background:linear-gradient(135deg,var(--acc),var(--acc2));border-color:transparent;color:#fff;box-shadow:0 8px 20px rgba(139,92,246,.3)}
.btn.primary:hover{box-shadow:0 10px 26px rgba(139,92,246,.45)}
.btn.wide{display:block;width:100%;margin-top:8px}
.btn.danger{border-color:#5a1a2a;color:#ff8ea0;background:#1a0a12}
.btn.danger:hover{background:var(--red);color:#fff;border-color:transparent}
.btn.gold{border-color:#4a3a10;color:#fbd46a}
.ripple{position:absolute;border-radius:50%;background:rgba(255,255,255,.35);transform:scale(0);animation:rip .6s ease-out forwards;pointer-events:none}
@keyframes rip{to{transform:scale(2.6);opacity:0}}

/* tables */
.tablewrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:13px}
th{text-align:left;font-size:11px;font-weight:600;color:var(--mut);text-transform:uppercase;letter-spacing:.8px;padding:8px 6px;border-bottom:1px solid var(--line)}
td{padding:9px 6px;border-bottom:1px solid #1d1338;vertical-align:middle;word-break:break-word}
tbody tr{animation:rowIn .4s var(--ease) both}
@keyframes rowIn{from{opacity:0;transform:translateX(-6px)}to{opacity:1;transform:none}}

/* my keys dropdown */
.mykeys-menu{display:none;background:#0c0719;border:1px solid var(--line);border-radius:14px;padding:12px;margin-bottom:12px;box-shadow:0 14px 32px rgba(0,0,0,.4)}
.mykeys-menu.open{display:block;animation:pageIn .3s var(--ease)}
.mykeys-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px}
.mykeys-actions{display:flex;gap:6px;flex-wrap:wrap}
.mykeys-row{display:flex;justify-content:space-between;gap:10px;align-items:center;padding:9px 0;border-bottom:1px solid #1d1338}
.mykeys-value{font-family:ui-monospace,Consolas,monospace;font-size:13px;word-break:break-all}
.mykeys-empty{color:var(--mut);font-size:12px;padding:6px 0}

/* toast */
.toast{position:fixed;left:50%;bottom:18px;transform:translate(-50%,24px);opacity:0;background:#140c26;border:1px solid var(--acc);color:var(--txt);padding:10px 16px;border-radius:12px;font-size:13px;box-shadow:0 10px 30px rgba(0,0,0,.5);transition:opacity .35s var(--ease),transform .4s var(--ease);pointer-events:none;z-index:50;max-width:90vw}
.toast.show{opacity:1;transform:translate(-50%,0)}
@media(max-width:700px){.grid{grid-template-columns:1fr}.stats{grid-template-columns:1fr}}
@media (prefers-reduced-motion: reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
.pricebox{display:flex;gap:10px;margin:12px 0}
.pricebox>div{flex:1;background:#0c0719;border:1px solid var(--line);border-radius:14px;padding:12px}
.pricebox small{color:var(--mut);font-size:11px;text-transform:uppercase;letter-spacing:1px}
.pricebox strong{display:block;font-size:22px;margin-top:4px;color:#fff}
.keyrow{display:flex;justify-content:space-between;align-items:center;gap:10px;background:#0c0719;border:1px solid var(--line);border-radius:12px;padding:10px 12px;margin:8px 0}
.keyrow .pn{font-size:12px;color:#b79cff;font-weight:600;margin-bottom:3px}
.keyrow .mono{font-size:14px;color:#fff}
.link{color:#b79cff;cursor:pointer;text-decoration:underline;text-underline-offset:3px}
.link:hover{color:#fff}
.pos{color:#4ade80;font-weight:600}
.neg{color:#ff8ea0;font-weight:600}
.genbtn{margin-top:4px}
#genMsg{margin-top:12px}

input:disabled{opacity:.5;cursor:not-allowed}
.combo{position:relative}
.combobox{cursor:pointer}
.combo-list{display:none;position:absolute;left:0;right:0;top:calc(100% + 4px);z-index:30;max-height:240px;overflow-y:auto;overscroll-behavior:contain;-webkit-overflow-scrolling:touch;touch-action:pan-y;background:#0c0719;border:1px solid var(--acc);border-radius:12px;box-shadow:0 14px 32px rgba(0,0,0,.55)}
.combo-list.open{display:block}
.combo-item{padding:11px 12px;cursor:pointer;border-bottom:1px solid #1d1338}
.combo-item:last-child{border-bottom:0}
.combo-item:hover{background:#1d1338}
.combo-empty{padding:11px 12px;color:var(--mut)}
.totalsmall{border:1px solid var(--line);background:#0c0719;border-radius:10px;padding:10px 14px;color:var(--mut);font-size:13px;white-space:nowrap}
.totalsmall b{color:#fff;font-size:16px;margin-left:6px}
.genbtn{margin-top:12px}
.switch{display:inline-flex;align-items:center;gap:8px;font:inherit;font-size:12px;font-weight:600;padding:6px 8px 6px 12px;border-radius:999px;border:1px solid var(--line);background:#0c0719;color:var(--mut);cursor:pointer}
.switch b{color:var(--txt)}
.switch i{width:34px;height:20px;border-radius:999px;background:#2a1c4a;position:relative;transition:background .25s}
.switch i::after{content:"";position:absolute;top:2px;left:2px;width:16px;height:16px;border-radius:50%;background:#fff;transition:transform .25s var(--ease)}
.switch.on{border-color:var(--red)}
.switch.on i{background:var(--red)}
.switch.on i::after{transform:translateX(14px)}
.maint{position:fixed;inset:0;z-index:40;display:none;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:24px;background:radial-gradient(ellipse at 50% 0,#24124a 0,#0a0614 60%)}
.maint.show{display:flex}
.maint .big{font-size:64px;margin-bottom:10px}
.maint h1{font-size:26px;margin-bottom:8px}
.maint p{max-width:340px;color:var(--mut);margin:0 0 20px}

/* ===== PREMIUM THEME (matches reference screenshot) ===== */
:root{--bg:#07040f;--acc:var(--acc);--acc2:var(--acc2);--line:rgba(139,92,246,.28);--mut:#8f84b4;--txt:#f1ecff}
html,body{font-family:Rajdhani,Roboto,"Segoe UI",system-ui,-apple-system,sans-serif;font-size:15px;font-weight:500;
background:
 radial-gradient(ellipse 85% 38% at 50% 105%,rgba(124,58,237,.34),transparent 70%),
 radial-gradient(ellipse 75% 30% at 50% -5%,rgba(139,92,246,.20),transparent 70%),
 linear-gradient(rgba(139,92,246,.055) 1px,transparent 1px) 0 0/34px 34px,
 linear-gradient(90deg,rgba(139,92,246,.055) 1px,transparent 1px) 0 0/34px 34px,
 #07040f;background-attachment:fixed;-webkit-font-smoothing:antialiased}
h1,h2,.btn,button,th{font-family:inherit}
h2{font-size:16px;font-weight:700;letter-spacing:.3px;margin:0 0 14px;color:#fff}
.wrap{max-width:1000px;padding:0 14px 40px}

/* top bar */
header.topbar{position:sticky;top:0;z-index:30;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:nowrap;
margin:0 -14px 16px;padding:12px 14px;background:rgba(8,4,17,.86);-webkit-backdrop-filter:blur(16px);backdrop-filter:blur(16px);
border-bottom:1px solid rgba(139,92,246,.22)}
.brandbox{display:flex;align-items:center;gap:12px;min-width:0}
.logo-tile{flex:0 0 auto;width:48px;height:48px;border-radius:15px;display:grid;place-items:center;color:#fff;
background:linear-gradient(145deg,#b45cff 0%,#7c3aed 55%,#5b21b6 100%);box-shadow:0 8px 22px rgba(139,92,246,.45),inset 0 1px 0 rgba(255,255,255,.3)}
.brandtxt{min-width:0;line-height:1.15}
.brand-title{font-size:18px;font-weight:700;color:#fff;letter-spacing:.2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.brand-sub{font-size:11px;font-weight:600;letter-spacing:3px;color:#9a8fc2;text-transform:uppercase;margin-top:3px;white-space:nowrap}
.balance-pill{flex:0 0 auto;padding:7px 15px;border-radius:999px;font-size:14px;font-weight:700;color:#fff;
background:linear-gradient(145deg,rgba(91,33,182,.55),rgba(46,16,101,.75));border:1px solid rgba(167,139,250,.55);box-shadow:0 0 18px rgba(139,92,246,.25)}
.balance-pill b{color:#fff}
.settings-trigger{flex:0 0 auto;width:48px;height:48px;border-radius:15px;border:1px solid rgba(167,139,250,.5);
background:linear-gradient(145deg,rgba(40,22,76,.9),rgba(16,9,32,.95));color:#eee4ff;box-shadow:0 6px 18px rgba(0,0,0,.35)}
.settings-trigger:hover{border-color:#a78bfa;background:linear-gradient(145deg,rgba(58,30,108,.95),rgba(22,12,44,.95))}

/* panels like the reference */
.panel{position:relative;border-radius:18px;padding:18px 16px 18px;
background:radial-gradient(110% 80% at 0% 0%,rgba(139,92,246,.20),transparent 48%),linear-gradient(180deg,#0d0818,#06030c);
border:1px solid rgba(139,92,246,.40);box-shadow:inset 0 1px 0 rgba(255,255,255,.04),0 18px 40px rgba(0,0,0,.45)}
.panel:hover{border-color:rgba(167,139,250,.6);box-shadow:inset 0 1px 0 rgba(255,255,255,.05),0 18px 44px rgba(0,0,0,.5)}
.stat,.pricebox>div,.keyrow,.ticket,.notice{background:rgba(0,0,0,.45);border-color:rgba(139,92,246,.25)}
.field{margin-bottom:14px}
.field label{font-size:14px;font-weight:500;color:#9b90c0;margin-bottom:7px}

/* inputs */
input,select,textarea{font-size:15px;font-weight:500;background-color:#000;border:1px solid rgba(139,92,246,.16);border-radius:14px;padding:13px 16px;color:#f1ecff}
input::placeholder,textarea::placeholder{color:#8f84b4;opacity:1}
input:focus,select:focus,textarea:focus{border-color:var(--acc);box-shadow:0 0 0 3px rgba(139,92,246,.22)}
select{-webkit-appearance:none;appearance:none;padding-right:42px;
background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%23d9ccff' stroke-width='2.4' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E");
background-repeat:no-repeat;background-position:right 15px center;background-size:16px}
input[type=file]{padding:10px 12px}
.combo input{padding-right:42px}
.combo::after{content:"";position:absolute;right:15px;top:0;bottom:0;width:16px;pointer-events:none;
background:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%23d9ccff' stroke-width='2.4' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E") center/16px no-repeat}
.combo-list{background:#07040f;border:1px solid rgba(139,92,246,.6);border-radius:14px}
.combo-item{padding:13px 16px;border-bottom:1px solid rgba(139,92,246,.12)}
.combo-item:hover{background:rgba(139,92,246,.16)}

/* buttons */
.btn{font-size:14px;font-weight:700;letter-spacing:.3px;border-radius:14px;padding:11px 16px;background:rgba(20,12,38,.9);border:1px solid rgba(139,92,246,.3)}
.btn.primary{background:linear-gradient(100deg,#5b2bb3 0%,#7c3aed 55%,#9a6bf0 100%);border:0;color:#fff;box-shadow:0 10px 26px rgba(124,58,237,.38),inset 0 1px 0 rgba(255,255,255,.22)}
.btn.primary:hover{box-shadow:0 12px 32px rgba(139,92,246,.55),inset 0 1px 0 rgba(255,255,255,.25)}
.btn:disabled,.btn.primary:disabled{opacity:.55;cursor:not-allowed;transform:none;filter:none;box-shadow:none}
.btn.wide{padding:15px 16px;font-size:16px;margin-top:10px}
.genbtn{margin-top:18px}
.btn.danger{background:rgba(255,59,92,.08);border-color:rgba(255,59,92,.35)}

/* key generator page */
#generator{max-width:640px;margin-left:auto;margin-right:auto}
.qty-row{display:flex;gap:12px;align-items:center}
.qty-row input{width:92px;text-align:left}
.qty-row .totalsmall{flex:1;text-align:right;background:rgba(0,0,0,.45);border-color:rgba(139,92,246,.25);border-radius:14px;padding:12px 16px}

/* tables */
th{color:#9b90c0;border-bottom:1px solid rgba(139,92,246,.25)}
td{border-bottom:1px solid rgba(139,92,246,.1)}

/* ===== slide-in menu ===== */
.settings-backdrop{background:rgba(3,1,8,.7);-webkit-backdrop-filter:blur(4px);backdrop-filter:blur(4px)}
.settings-menu{left:auto;right:0;width:min(340px,90vw);padding:18px 14px 28px;
background:radial-gradient(120% 50% at 100% 0%,rgba(139,92,246,.26),transparent 60%),linear-gradient(180deg,#130a24,#06030d);
border-left:1px solid rgba(139,92,246,.4);border-right:0;box-shadow:-20px 0 60px rgba(0,0,0,.65);transform:translateX(105%)}
.settings-menu.open{transform:none}
.drawer-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:14px}
.drawer-user{display:flex;align-items:center;gap:12px;min-width:0}
.avatar{flex:0 0 auto;width:46px;height:46px;border-radius:15px;display:grid;place-items:center;font-size:20px;font-weight:700;color:#fff;
background:linear-gradient(145deg,#b45cff,var(--acc2));box-shadow:0 6px 18px rgba(139,92,246,.4)}
.drawer-user b{display:block;font-size:16px;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:170px}
.role-badge{display:inline-block;margin-top:3px;font-size:10px;font-weight:700;letter-spacing:2px;padding:2px 9px;border-radius:999px;
color:#e6d9ff;background:rgba(139,92,246,.22);border:1px solid rgba(167,139,250,.45)}
.drawer-close{flex:0 0 auto;width:40px;height:40px;border-radius:12px;border:1px solid rgba(167,139,250,.35);background:rgba(20,12,38,.8);color:#e6d9ff;display:grid;place-items:center;cursor:pointer;padding:0}
.drawer-balance{display:flex;align-items:center;justify-content:space-between;padding:13px 16px;border-radius:16px;margin-bottom:6px;
background:linear-gradient(120deg,rgba(91,33,182,.5),rgba(30,12,66,.7));border:1px solid rgba(167,139,250,.4);color:#cfc2f2;font-size:14px}
.drawer-balance b{color:#fff;font-size:19px}
.settings-menu .drawer-section{font-size:11px;font-weight:700;letter-spacing:2.4px;color:#7d70a8;margin:18px 6px 6px}
.settings-menu .mi{display:flex;align-items:center;gap:13px;width:100%;margin:3px 0;padding:12px 13px;border:1px solid transparent;border-radius:14px;
background:transparent;color:#d8cef4;font:inherit;font-size:15px;font-weight:600;text-align:left;cursor:pointer;transition:background .2s,border-color .2s,transform .15s}
.settings-menu .mi svg{flex:0 0 auto;color:#a78bfa}
.settings-menu .mi span{flex:1}
.settings-menu .mi:hover{background:rgba(139,92,246,.13);border-color:rgba(139,92,246,.3)}
.settings-menu .mi:active{transform:scale(.98)}
.settings-menu .mi.active{background:linear-gradient(100deg,#5b2bb3,var(--acc));border-color:transparent;color:#fff;box-shadow:0 8px 22px rgba(124,58,237,.4)}
.settings-menu .mi.active svg{color:#fff}
.settings-menu .mi .state{font-style:normal;font-size:12px;color:#9b90c0;margin-right:2px}
.settings-menu .mi .tog{flex:0 0 auto;width:38px;height:22px;border-radius:999px;background:#2a1c4a;position:relative;transition:background .25s}
.settings-menu .mi .tog::after{content:"";position:absolute;top:3px;left:3px;width:16px;height:16px;border-radius:50%;background:#fff;transition:transform .25s var(--ease)}
.settings-menu .mi.on .tog{background:var(--red)}
.settings-menu .mi.on .tog::after{transform:translateX(16px)}
.settings-menu .mi.on .state b{color:#ff8ea0}
.settings-menu .mi.logout{margin-top:18px;color:#ff9db0;background:rgba(255,59,92,.07);border-color:rgba(255,59,92,.3)}
.settings-menu .mi.logout svg{color:#ff8ea0}
.settings-menu .mi.logout:hover{background:rgba(255,59,92,.16)}
footer{color:#5b5080}

/* fixes */
.settings-menu .drawer-close{display:grid;place-items:center;width:40px;height:40px;margin:0;padding:0;flex:0 0 auto;text-align:center}
.brand-sub{letter-spacing:2.4px}
@media(max-width:400px){.brand-sub{font-size:10px;letter-spacing:1.8px}.brand-title{font-size:17px}.logo-tile{width:44px;height:44px}.settings-trigger{width:44px;height:44px}.brandbox{gap:10px}.balance-pill{padding:6px 12px}}

/* ===== v3: currency, wallet, analytics, discord ===== */
.cur-wrap{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:8px 2px 2px;color:#9b90c0;font-size:14px}
.settings-menu .cur-seg{display:inline-flex;padding:3px;border-radius:12px;background:rgba(0,0,0,.5);border:1px solid rgba(139,92,246,.3)}
.settings-menu .cur-seg button{display:block;width:auto;margin:0;padding:7px 14px;border:0;border-radius:9px;background:transparent;color:#a99dd0;font:inherit;font-size:13px;font-weight:700;letter-spacing:.4px;cursor:pointer}
.settings-menu .cur-seg button.on{background:linear-gradient(100deg,#5b2bb3,var(--acc));color:#fff;box-shadow:0 4px 14px rgba(124,58,237,.45)}
.balance-pill{cursor:pointer}
.center{text-align:center}
.hint{font-size:12px;color:#8f84b4;margin-top:6px}

/* wallet */
.wallet-hero{position:relative;overflow:hidden;border-radius:22px;padding:20px 18px 16px;margin-bottom:14px;color:#fff;
background:radial-gradient(120% 120% at 100% 0%,rgba(196,132,252,.55),transparent 55%),linear-gradient(135deg,#4c1d95 0%,var(--acc2) 55%,#2e1065 100%);
border:1px solid rgba(196,167,255,.45);box-shadow:0 18px 44px rgba(91,33,182,.45),inset 0 1px 0 rgba(255,255,255,.2)}
.wallet-hero::after{content:"";position:absolute;right:-40px;bottom:-60px;width:180px;height:180px;border-radius:50%;border:28px solid rgba(255,255,255,.06);pointer-events:none}
.wh-row{display:flex;justify-content:space-between;align-items:center}
.wh-label{font-size:13px;letter-spacing:2px;text-transform:uppercase;color:#e4d7ff;font-weight:600}
.wh-badge{font-size:11px;font-weight:700;letter-spacing:1.5px;padding:3px 10px;border-radius:999px;background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.3)}
.wh-amt{font-size:38px;font-weight:700;letter-spacing:.5px;margin:8px 0 14px;line-height:1.1;word-break:break-word}
.wh-stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;position:relative;z-index:1}
.wh-stats>div{background:rgba(0,0,0,.28);border:1px solid rgba(255,255,255,.12);border-radius:14px;padding:9px 10px}
.wh-stats small{display:block;font-size:11px;letter-spacing:1px;text-transform:uppercase;color:#d9c9ff}
.wh-stats b{display:block;font-size:15px;margin-top:2px;word-break:break-word}
.pay-info{border-radius:16px;padding:12px 14px;margin-bottom:16px;background:rgba(139,92,246,.09);border:1px dashed rgba(167,139,250,.5)}
.pi-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;font-size:12px;letter-spacing:2px;text-transform:uppercase;color:#b9a6ee;font-weight:700}
.pi-body{white-space:pre-line;color:#efe9ff;font-size:15px;line-height:1.5;word-break:break-word}
.mini{font:inherit;font-size:12px;font-weight:700;padding:5px 12px;border-radius:999px;border:1px solid rgba(167,139,250,.5);background:rgba(139,92,246,.18);color:#e9ddff;cursor:pointer;letter-spacing:.5px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
.chip{font:inherit;font-size:14px;font-weight:700;padding:9px 14px;border-radius:999px;border:1px solid rgba(139,92,246,.35);background:rgba(0,0,0,.45);color:#cfc4ee;cursor:pointer;transition:all .2s}
.chip:hover{border-color:#a78bfa;color:#fff}
.chip.on{background:linear-gradient(100deg,#5b2bb3,var(--acc));border-color:transparent;color:#fff;box-shadow:0 6px 16px rgba(124,58,237,.4)}
.amt-input{font-size:24px;font-weight:700;padding:14px 16px}
.drop{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;min-height:120px;padding:16px;text-align:center;cursor:pointer;position:relative;overflow:hidden;
border-radius:16px;border:1.5px dashed rgba(167,139,250,.55);background:rgba(0,0,0,.4);color:#b9a6ee;transition:border-color .2s,background .2s}
.drop:hover{border-color:#c4a7ff;background:rgba(139,92,246,.1)}
.drop input{position:absolute;inset:0;opacity:0;cursor:pointer;width:100%;height:100%;padding:0}
.drop svg{color:#a78bfa}
.drop b{color:#fff;font-size:15px;display:block}
.drop small{color:#8f84b4;display:block}
.drop img{display:none;max-height:150px;max-width:100%;border-radius:12px;border:1px solid rgba(167,139,250,.4)}
.drop.has img{display:block}.drop.has .drop-t{display:none}
.tcard{border-radius:16px;padding:13px 14px;margin:10px 0;background:rgba(0,0,0,.42);border:1px solid rgba(139,92,246,.22);border-left:4px solid var(--acc)}
.tcard.st-pending{border-left-color:#f59e0b}.tcard.st-approved{border-left-color:#22c55e}.tcard.st-rejected{border-left-color:#ff3b5c}
.tc-top{display:flex;align-items:center;gap:12px}
.tc-av{flex:0 0 auto;width:40px;height:40px;border-radius:13px;display:grid;place-items:center;font-weight:700;color:#fff;background:linear-gradient(145deg,#b45cff,var(--acc2))}
.tc-main{flex:1;min-width:0}.tc-main b{display:block;color:#fff;font-size:16px;word-break:break-word}
.tc-amt{font-size:18px;font-weight:700;color:#fff;text-align:right;white-space:nowrap}
.badge{display:inline-block;font-size:11px;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;padding:3px 10px;border-radius:999px}
.badge.pending{background:rgba(245,158,11,.15);color:#fbbf24;border:1px solid rgba(245,158,11,.45)}
.badge.approved{background:rgba(34,197,94,.14);color:#4ade80;border:1px solid rgba(34,197,94,.45)}
.badge.rejected{background:rgba(255,59,92,.14);color:#ff8ea0;border:1px solid rgba(255,59,92,.45)}
.tc-meta{margin-top:8px;font-size:13px;color:#a99dd0;word-break:break-word}
.tc-actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
.tc-actions .btn{flex:1;min-width:110px;padding:10px 12px}
.sec-head{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:6px}
.sec-head h2{margin:0}
.count-dot{display:inline-grid;place-items:center;min-width:22px;height:22px;padding:0 6px;border-radius:999px;background:#f59e0b;color:#1a1000;font-size:12px;font-weight:700;margin-left:8px}

/* analytics */
.range{display:flex;gap:6px;flex-wrap:wrap}
.range .chip{margin:0;padding:7px 12px;font-size:13px}
.an-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;margin-bottom:12px}
.an-card{border-radius:16px;padding:13px 14px;background:radial-gradient(100% 90% at 0% 0%,rgba(139,92,246,.2),transparent 55%),linear-gradient(180deg,#0d0818,#06030c);border:1px solid rgba(139,92,246,.35)}
.an-card small{display:block;font-size:11px;letter-spacing:1.4px;text-transform:uppercase;color:#9b90c0;font-weight:600}
.an-card b{display:block;font-size:21px;color:#fff;margin-top:3px;word-break:break-word}
.an-card span{display:block;font-size:12px;color:#8f84b4;margin-top:2px}
.an-card.good b{color:#4ade80}.an-card.warn b{color:#fbbf24}
#anBody.loading{opacity:.5;transition:opacity .2s}
.chart-cap{font-size:14px;color:#cfc4ee;min-height:22px;margin:2px 0 8px}
.chart-cap b{color:#fff}
svg.chart{width:100%;height:auto;display:block;overflow:visible}
svg.chart .bar{fill:url(#barg);cursor:pointer;transition:opacity .15s}
svg.chart .bar:hover,svg.chart .bar.sel{fill:#c4a7ff}
svg.chart text{fill:#8f84b4;font-size:9px;font-family:inherit}
svg.chart line{stroke:rgba(139,92,246,.18);stroke-width:1}
.hbar{margin:11px 0}
.hbar-top{display:flex;justify-content:space-between;gap:10px;font-size:14px;color:#efe9ff}
.hbar-top span:last-child{color:#cfc4ee;white-space:nowrap}
.hbar-track{height:9px;border-radius:999px;background:rgba(139,92,246,.14);margin-top:5px;overflow:hidden}
.hbar-fill{height:100%;border-radius:999px;background:linear-gradient(90deg,#5b2bb3,#a78bfa)}
.feed-item{display:flex;gap:11px;align-items:flex-start;padding:10px 0;border-bottom:1px solid rgba(139,92,246,.12)}
.feed-item:last-child{border-bottom:0}
.feed-ic{flex:0 0 auto;width:34px;height:34px;border-radius:11px;display:grid;place-items:center;font-size:16px;background:rgba(139,92,246,.16);border:1px solid rgba(139,92,246,.3)}
.feed-main{flex:1;min-width:0;font-size:14px;color:#efe9ff;word-break:break-word}
.feed-main small{display:block;color:#8f84b4;font-size:12px}
.feed-amt{font-weight:700;white-space:nowrap;font-size:14px}
.online-chip{display:inline-flex;align-items:center;gap:7px;padding:6px 12px;margin:4px 6px 0 0;border-radius:999px;font-size:14px;color:#dff7e7;background:rgba(34,197,94,.1);border:1px solid rgba(34,197,94,.4)}
.online-chip::before{content:"";width:8px;height:8px;border-radius:50%;background:#22c55e;box-shadow:0 0 8px #22c55e}
@media(min-width:760px){.an-grid{grid-template-columns:repeat(4,1fr)}}
.hook-row{margin-bottom:16px}
.hook-row .btn{margin-top:8px}
.auth-tabs{display:flex;gap:8px;margin:14px 0 6px}
.auth-tab{flex:1;padding:10px;border-radius:12px;border:1px solid var(--line);background:transparent;color:#efe9ff;font-weight:700;cursor:pointer}
.auth-tab.active{background:linear-gradient(90deg,#7c3aed,#a855f7);border-color:transparent}
.profile-head{display:flex;align-items:center;gap:14px;margin-bottom:14px}
.profile-head .avatar{width:72px;height:72px;font-size:28px}

/* ===== login portal (matches the reference screen) ===== */
.lx-screen{position:fixed;inset:0;z-index:20;display:grid;place-items:center;padding:16px;
  background:radial-gradient(ellipse 80% 42% at 50% 0%,rgba(139,92,246,.22),transparent 70%),var(--bg);transition:opacity .35s ease}
.lx-screen.leaving{opacity:0}
.lx-card{position:relative;width:min(86vw,380px);padding:1px;border-radius:22px;
  
  background:linear-gradient(160deg,var(--acc2),var(--acc) 45%,var(--line) 80%,var(--acc2));box-shadow:0 0 40px rgba(139,92,246,.25)}
.lx-inner{position:relative;padding:30px 24px 22px;
  border-radius:22px;
  background:radial-gradient(120% 60% at 50% 0%,rgba(139,92,246,.28),transparent 70%),linear-gradient(180deg,var(--panel),var(--bg));border-radius:21px}
.lx-corner{position:absolute;top:14px;right:16px;border-radius:999px !important;font-family:Rajdhani,sans-serif;font-size:12px;font-weight:700;letter-spacing:1.5px;
  color:var(--txt);background:rgba(139,92,246,.18);border:1px solid rgba(167,139,250,.7);border-radius:8px;padding:7px 12px;cursor:pointer}
.lx-corner:hover{background:rgba(139,92,246,.35)}
.lx-eye{font-family:Rajdhani,sans-serif;font-size:11px;font-weight:700;letter-spacing:3.4px;color:var(--mut);text-align:center;margin-top:20px}
.lx-title{font-family:Orbitron,Rajdhani,sans-serif;font-weight:800;font-size:clamp(22px,7vw,28px);line-height:1.12;color:var(--txt);text-align:center;margin:12px 0 0;letter-spacing:1px}
.lx-mode{font-family:Orbitron,sans-serif;font-weight:800;font-size:clamp(24px,8vw,30px);color:var(--acc);text-align:center;letter-spacing:2px;margin-top:4px;text-shadow:0 0 18px rgba(139,92,246,.55)}
.lx-rule{width:60%;height:2px;margin:14px auto 22px;background:linear-gradient(90deg,transparent,var(--acc),transparent);box-shadow:0 0 12px var(--acc)}
.lx-field{margin-bottom:14px}
.lx-card input{height:50px;font-family:Rajdhani,sans-serif;font-size:16px;font-weight:500;color:var(--txt);background:rgba(0,0,0,.35);
  border:1px solid var(--line);border-radius:14px;padding:0 16px;box-shadow:none;margin:0}
.lx-card input::placeholder{color:var(--mut);opacity:1}
.lx-card input:focus{border-color:var(--acc);box-shadow:0 0 0 3px rgba(139,92,246,.25)}
.lx-btn{display:block;width:100%;height:56px;margin-top:6px;border:0;border-radius:14px;cursor:pointer;
  background:linear-gradient(90deg,var(--acc),var(--acc2));color:#fff;font-family:Orbitron,sans-serif;font-weight:800;font-size:16px;letter-spacing:2px;
  box-shadow:0 0 22px rgba(139,92,246,.45)}
.lx-btn:disabled{opacity:.6;cursor:wait}
.lx-links{display:flex;justify-content:center;align-items:center;gap:10px;flex-wrap:wrap;margin-top:24px;padding-top:16px;
  border-top:1px solid var(--line);font-family:Rajdhani,sans-serif;font-size:13px;font-weight:600;color:var(--mut)}
.lx-links a{color:var(--txt);text-decoration:none}
.lx-links a:hover{color:var(--acc2);text-decoration:underline}
.lx-links span{color:var(--mut)}
.md-stats{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.md-card{background:rgba(0,0,0,.25);border:1px solid var(--line);border-radius:12px;padding:10px}
.md-card span{display:block;font-size:11px;color:var(--mut);letter-spacing:.4px}
.md-card b{font-size:15px;color:var(--txt)}
.md-bars{display:flex;align-items:flex-end;gap:6px;height:130px;padding-top:6px}
.md-bar{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%;gap:4px;min-width:0}
.md-bar i{display:block;width:100%;border-radius:8px 8px 3px 3px;background:linear-gradient(180deg,var(--acc2),var(--acc))}
.md-bar em{font-style:normal;font-size:9px;color:var(--mut);white-space:nowrap}
.md-bar small{font-size:10px;color:var(--mut)}
.md-filter{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px}
.md-f{padding:6px 10px;font-size:12px}
.md-row{display:flex;justify-content:space-between;gap:10px;padding:10px 0;border-bottom:1px solid var(--line)}
.md-row small{display:block;color:var(--mut);font-size:11px}
.md-amt{font-weight:700;text-align:right;white-space:nowrap;font-size:14px}
.md-pos{color:var(--ok)}
.md-neg{color:var(--red)}
.settings-menu .mi{font-size:13px!important;padding:8px 10px!important;gap:10px!important;margin:2px 0!important}
.settings-menu .mi svg{width:16px;height:16px}
.settings-menu .drawer-section{font-size:10px!important;margin:12px 6px 4px!important}
#nav button{font-size:11px!important;padding:6px 10px!important}
.ffg-card{display:grid;grid-template-columns:1fr 1.1fr;gap:12px;align-items:center;padding:14px;border:1px solid rgba(139,92,246,.45);border-radius:16px;margin-bottom:14px}
.ffg-info{display:grid;gap:5px;font-size:.92rem}
.ffg-title{font-weight:800;font-size:1.05rem}
.ffg-status{font-weight:700}
.ffg-status .dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px;background:#64748b}
.ffg-status.on .dot{background:#22c55e;box-shadow:0 0 8px #22c55e}
.ffg-status.off{color:#f87171}
.ffg-glory{font-weight:700}
.ffg-actions{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.ffg-actions .btn{width:100%}
.ffg-details{grid-column:1/-1;display:none;padding:10px;border-radius:12px;background:rgba(0,0,0,.25)}
.ffg-details.open{display:block}
@media (max-width:480px){.ffg-card{grid-template-columns:1fr}}
.gg-map-head{display:flex;justify-content:space-between;font-size:.78rem;letter-spacing:.12em;color:#c4b5fd;margin:4px 2px 12px}
.gg-card{border:1px solid rgba(139,92,246,.55);border-radius:20px;padding:16px;margin-bottom:16px;background:linear-gradient(160deg,#1f1140,#0d0820 70%);box-shadow:0 0 24px rgba(124,58,237,.25)}
.gg-head{display:flex;gap:12px;align-items:center;margin-bottom:12px}
.gg-avatar{min-width:64px;height:64px;border-radius:16px;display:grid;place-items:center;background:linear-gradient(135deg,#7c3aed,#4c1d95);font-weight:800;color:#fff}
.gg-clan{font-size:1.2rem;font-weight:800;color:#f5f3ff;letter-spacing:.04em}
.gg-sub{font-size:.8rem;color:#a78bfa;font-family:monospace}
.gg-kpis,.gg-stats,.gg-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.gg-stats{grid-template-columns:repeat(3,1fr)}
.gg-card .gg-kpis>div,.gg-card .gg-stats>div,.gg-card .gg-grid>div,.gg-card .gg-grp-head>div{background:rgba(255,255,255,.04);border:1px solid rgba(167,139,250,.25);border-radius:14px;padding:10px;min-width:0}
.gg-card small{display:block;color:#a78bfa;font-size:.7rem;letter-spacing:.08em;text-transform:uppercase}
.gg-card b{display:block;font-size:1.05rem;color:#ede9fe;margin-top:4px;word-break:break-all}
.gg-sec{margin:14px 0 8px;color:#c4b5fd;font-weight:700}
.gg-group{border:1px solid rgba(139,92,246,.5);border-radius:16px;padding:12px;background:rgba(10,6,25,.6)}
.gg-grp-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px}
.gg-grp-head>div{flex:1;min-width:90px}
.gg-pill{padding:6px 12px;border-radius:999px;font-weight:700;font-size:.8rem;border:1px solid #22c55e;color:#4ade80;background:rgba(34,197,94,.1)}
.gg-pill.off{border-color:#f87171;color:#f87171;background:rgba(248,113,113,.1)}
.gg-btns{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:12px 0}
.gg-btns .btn{width:100%}
.gg-del{color:#f87171!important}
.gg-details{display:none;margin-top:10px}
.gg-details.open{display:block}
.gg-tbl{overflow-x:auto}
.gg-tbl table{width:100%;border-collapse:collapse;font-size:.85rem}
.gg-tbl th{color:#a78bfa;text-align:left;padding:6px;border-bottom:1px solid rgba(167,139,250,.3)}
.gg-tbl td{padding:8px 6px;border-bottom:1px solid rgba(255,255,255,.06);color:#ede9fe}
@media (max-width:480px){.gg-stats{grid-template-columns:1fr 1fr}.gg-btns,.gg-grid{grid-template-columns:1fr 1fr}}
.gg-card{background:linear-gradient(160deg,#0b0618,#040208 70%);border-color:rgba(124,58,237,.45)}
.gg-card.on{animation:ggPulse 3s ease-in-out infinite}
@keyframes ggPulse{0%,100%{box-shadow:0 0 0 rgba(124,58,237,0)}50%{box-shadow:0 0 22px rgba(124,58,237,.4)}}
@keyframes ggBlink{0%,100%{opacity:1}50%{opacity:.15}}
@keyframes ggRun{0%{background-position:0 0}100%{background-position:200% 0}}
@keyframes ggShim{0%{transform:translateX(-100%)}100%{transform:translateX(100%)}}
.gg-dot{display:inline-block;width:9px;height:9px;border-radius:50%;background:#22c55e;margin-right:6px;vertical-align:middle;animation:ggBlink 1.2s infinite}
.gg-pill.off .gg-dot{background:#f87171;animation:none}
.gg-runline{height:4px;border-radius:4px;margin:12px 0;background:linear-gradient(90deg,transparent,#a78bfa,#22c55e,#a78bfa,transparent);background-size:200% 100%;animation:ggRun 2s linear infinite}
.gg-head{align-items:center}
.gg-logo{width:64px;height:64px;display:grid;place-items:center;border-radius:16px;background:rgba(124,58,237,.18);flex-shrink:0}
.gg-namebox{min-width:0}
.gg-clan{font-size:1.15rem;font-weight:800;color:#f5f3ff;letter-spacing:.03em}
.gg-lv{font-size:.7rem;color:#fbbf24;border:1px solid #fbbf24;border-radius:6px;padding:1px 6px;margin-left:4px}
.gg-idrow{display:flex;align-items:center;flex-wrap:wrap;gap:4px;margin-top:4px}
.gg-copy{margin-left:6px;padding:3px 10px;border-radius:8px;border:1px solid #a78bfa;background:transparent;color:#ddd6fe;font-size:.75rem;cursor:pointer}
.gg-details{display:block!important;max-height:0;overflow:hidden;opacity:0;transition:max-height .45s ease,opacity .3s ease,margin .3s}
.gg-details.open{max-height:1600px;opacity:1;margin-top:10px}
.gg-loading{position:relative;overflow:hidden;display:grid;gap:8px;padding:12px;border-radius:14px;background:rgba(255,255,255,.03)}
.gg-loading span{display:block;height:14px;border-radius:8px;background:rgba(167,139,250,.18)}
.gg-loading::after{content:"";position:absolute;inset:0;background:linear-gradient(90deg,transparent,rgba(196,181,253,.22),transparent);animation:ggShim 1.4s infinite}
.gg-chips{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.gg-chip{border:1px solid rgba(167,139,250,.35);border-radius:12px;padding:8px 10px;background:rgba(255,255,255,.03);min-width:0}
.gg-chip b{display:block;font-size:.9rem;word-break:break-all;margin:0}
.gg-chip small{display:block;font-size:.65rem;color:#a78bfa;margin-top:2px;text-transform:none;letter-spacing:0}
@media (max-width:480px){.gg-chips{grid-template-columns:1fr}}
.gg-card{position:relative;background:linear-gradient(160deg,#1a1a1a,#0f0f10);border:1px solid rgba(245,158,11,.35);border-radius:18px;padding:16px;margin-bottom:16px}
.gg-card.on{animation:none}
.gg-super{position:absolute;top:0;right:0;background:linear-gradient(90deg,#f59e0b,#fbbf24);color:#1a1200;font-weight:800;font-size:.72rem;padding:5px 12px;border-radius:0 16px 0 12px}
.gg-top{display:flex;gap:14px;align-items:flex-start;margin-top:6px}
.gg-avatar-box{position:relative;width:76px;height:76px;border-radius:12px;background:#262626;display:grid;place-items:center;font-weight:800;font-size:1.3rem;color:#fde68a;flex-shrink:0;overflow:hidden}
.gg-lvl{position:absolute;left:0;right:0;bottom:0;text-align:center;font-size:.68rem;background:rgba(0,0,0,.8);color:#fff;padding:2px 0}
.gg-clan{font-size:1.25rem;font-weight:800;color:#e5e7eb;letter-spacing:.03em}
.gg-sub{font-size:.78rem;color:#9ca3af;font-family:monospace;margin-top:4px}
.gg-copyrow{margin-top:6px}
.gg-copy{padding:3px 10px;border-radius:8px;border:1px solid #9ca3af;background:transparent;color:#e5e7eb;font-size:.72rem;cursor:pointer}
.gg-label{font-size:.72rem;color:#9ca3af;margin-top:10px}
.gg-big{font-size:1.6rem;font-weight:800;color:#f3f4f6}
.gg-card .gg-stats{display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-top:14px}
.gg-card .gg-stats>div{text-align:left}
.gg-link{position:relative;display:grid;grid-template-columns:1fr 1fr;gap:56px;align-items:center;margin:16px 0;padding:12px;border:1px solid #2d2d2d;border-radius:16px}
.gg-box{border:1px solid #3a3a3a;border-radius:12px;padding:12px;background:#171717;min-width:0}
.gg-box.run{border-color:rgba(34,197,94,.5)}
.gg-box small,.gg-card small{display:block;color:#9ca3af;font-size:.68rem;letter-spacing:.06em;text-transform:uppercase}
.gg-box b{display:block;color:#f3f4f6;margin:3px 0 8px;word-break:break-all}
.gg-gl{font-size:1.05rem;color:#86efac;font-weight:700}
.gg-conn{position:absolute;left:50%;top:50%;width:44px;height:2px;transform:translate(-50%,-50%);background:repeating-linear-gradient(90deg,#22c55e 0 6px,transparent 6px 12px);background-size:24px 2px;animation:ggRtl .8s linear infinite}
@keyframes ggRtl{from{background-position:0 0}to{background-position:-24px 0}}
.gg-dot{animation:none}
.gg-runline{display:none}
.gg-loading::after{display:none}
.gg-cap{display:flex;justify-content:space-between;font-size:.85rem;color:#9ca3af;margin:4px 2px 6px}
.gg-capbar{height:6px;border-radius:6px;background:#262626;overflow:hidden;margin-bottom:14px}
.gg-capbar i{display:block;height:100%;background:#f59e0b}
.gg-card .gg-group{border:1px solid #2d2d2d;background:#141414}
.gg-card .gg-grp-head b{color:#f3f4f6}
.gg-card .gg-chip{background:#171717;border-color:#3a3a3a}
.gg-card .gg-btns .btn{background:#1c1c1c;border-color:#3a3a3a}
</style></head>
<body>
<section class="lx-screen" id="loginScreen"><div class="lx-card"><div class="lx-inner">
<button type="button" class="lx-corner" id="authCorner" onclick="authTab(authMode==='login'?'register':'login')">REGISTER</button>
<div class="lx-eye">FREE FIRE KEYS · RESELLER PORTAL</div>
<h1 class="lx-title">RESELLER<br>DASHBOARD</h1>
<div class="lx-mode" id="loginMode">LOGIN</div>
<div class="lx-rule"></div>
<form id="loginForm">
<div class="lx-field"><input id="loginName" autocomplete="username" required placeholder="Username"></div>
<div class="lx-field"><input id="loginPass" type="password" autocomplete="current-password" required placeholder="Password"></div>
<button class="lx-btn" id="loginSubmit" type="submit">SIGN IN →</button>
<div class="login-loading" id="loginLoading" role="status" aria-live="polite"><span class="login-spinner" aria-hidden="true"></span><span>PLEASE WAIT...</span></div>
</form>
<form id="registerForm" class="hidden">
<div class="lx-field"><input id="regName" autocomplete="username" required maxlength="30" placeholder="Username"></div>
<div class="lx-field"><input id="regEmail" type="email" autocomplete="email" required maxlength="120" placeholder="Email"></div>
<div class="lx-field"><input id="regPass" type="password" autocomplete="new-password" required minlength="6" maxlength="64" placeholder="Password (min 6 characters)"></div>
<div class="lx-field"><input id="regPass2" type="password" autocomplete="new-password" required minlength="6" maxlength="64" placeholder="Confirm password"></div>
<button class="lx-btn" id="regSubmit" type="submit">CREATE ACCOUNT →</button>
</form>
<div class="lx-links"><a href="#" data-doc="terms">Terms of Service</a><span>·</span><a href="#" data-doc="privacy">Privacy Policy</a><span>·</span><a href="#" data-doc="returns">Returns</a></div>
</div></div></section>

<div class="app" id="app" style="display:none"><div class="wrap">
<header class="topbar">
<div class="brandbox"><div class="logo-tile"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 3h12l4 6-10 13L2 9Z"/><path d="M11 3 8 9l4 13 4-13-3-6"/><path d="M2 9h20"/></svg></div><div class="brandtxt"><div class="brand-title" id="panelTitle">Seller Panel</div><div class="brand-sub">Premium License</div></div></div>
<div class="headright" style="flex-wrap:nowrap">
<div class="balance-pill" title="Wallet" onclick="if(current&&(current.role==='reseller'||current.role==='customer'))showPage('topup')"><b id="balance">Rs 0</b></div>
<button class="settings-trigger" id="settingsToggle" type="button" aria-label="Open menu" title="Menu" onclick="toggleSettingsMenu()"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button>
</div>
</header>

<div class="mykeys-menu" id="myKeysMenu">
<div class="mykeys-head"><b>My keys</b><div class="mykeys-actions"><button class="btn primary" onclick="copyAllMyKeys()">Copy all</button><button class="btn" onclick="toggleMyKeysMenu(false)">Close</button></div></div>
<div id="myKeysDropdownList"></div>
</div>

<div class="settings-backdrop" id="settingsBackdrop" onclick="toggleSettingsMenu(false)"></div>
<aside class="settings-menu" id="settingsMenu" aria-label="Dashboard menu">
<div class="drawer-head"><div class="drawer-user"><div class="avatar" id="drawerAvatar">S</div><div><b id="drawerName">—</b><span class="role-badge" id="drawerRole">RESELLER</span></div></div><button class="drawer-close" type="button" aria-label="Close menu" onclick="toggleSettingsMenu(false)"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg></button></div>
<div class="drawer-balance"><span>Wallet balance</span><b id="drawerBalance">Rs 0</b></div>
<div class="cur-wrap"><span>Currency</span><div class="cur-seg"><button type="button" data-cur="LKR">Rs · LKR</button><button type="button" data-cur="USD">$ · USD</button></div></div>
<div class="drawer-section">Main</div>
<button class="mi" data-page="gloryshop"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2 4 6v6c0 5 3.5 8.5 8 10 4.5-1.5 8-5 8-10V6z"/><path d="m9 12 2 2 4-4"/></svg><span>Glory FF Pro</span></button>
<button class="mi" data-page="likes"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1 1.1L12 21l7.8-7.5 1-1.1a5.5 5.5 0 0 0 0-7.8z"/></svg><span>Likes</span></button>
<button class="mi "  data-page="generator"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/></svg><span>Generate Keys</span></button>
<button class="mi " id="myKeysSettingsBtn" data-page="keys"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.586 17.414A2 2 0 0 0 2 18.828V21a1 1 0 0 0 1 1h3a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h1a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h.172a2 2 0 0 0 1.414-.586l.814-.814a6.5 6.5 0 1 0-4-4z"/><circle cx="16.5" cy="7.5" r=".5"/></svg><span data-res="My Keys" data-adm="All Sold Keys">My Keys</span></button>
<button class="mi admin-only" data-page="ffglory"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2 4 6v6c0 5 3.5 8.5 8 10 4.5-1.5 8-5 8-10V6z"/><path d="m9 12 2 2 4-4"/></svg><span>Glory Admin Panel</span></button><div class="drawer-section">Wallet &amp; Help</div>
<button class="mi "  data-page="topup"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 7V4a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1"/><path d="M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4"/></svg><span data-res="Wallet / Top Up" data-adm="Top-up Requests">Wallet / Top Up</span></button>
<button class="mi admin-only" data-page="likesadmin"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3v18h18"/><path d="M7 14l4-4 3 3 5-6"/></svg><span>Likes Admin</span></button>
<button class="mi admin-only" data-page="apiprices"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="12" y1="1" x2="12" y2="23"/><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg><span>API Prices</span></button>
<button class="mi admin-only" data-page="feed"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 11a9 9 0 0 1 9 9"/><path d="M4 4a16 16 0 0 1 16 16"/><circle cx="5" cy="19" r="1"/></svg><span>Purchases Feed</span></button>
<button class="mi "  data-page="support"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg><span data-res="Customer Support" data-adm="Support Inbox">Customer Support</span></button>
<button class="mi "  data-page="downloads"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/></svg><span data-res="Downloads" data-adm="Manage Downloads">Downloads</span></button>
<button class="mi"  data-page="mydash"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/></svg><span>My Dashboard</span></button>
<button class="mi"  data-page="profile"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg><span>My Profile</span></button>
<div class="drawer-section staff-only">Admin controls</div>
<button class="mi admin-only" data-page="analytics"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3v18h18"/><path d="M7 15v3"/><path d="M12 9v9"/><path d="M17 5v13"/></svg><span>Analytics</span></button>
<button class="mi admin-only" data-page="discord"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/></svg><span>Discord Alerts</span></button>
<button class="mi reseller-only" data-page="subres"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M19 8v6M22 11h-6"/></svg><span>Sub-Resellers</span></button>
<button class="mi admin-only" data-page="accounts"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="9" cy="7" r="4"/><path d="M2 21v-2a4 4 0 0 1 4-4h6a4 4 0 0 1 4 4v2"/><path d="M16 3.1a4 4 0 0 1 0 7.8M22 21v-2a4 4 0 0 0-3-3.9"/></svg><span>All Accounts</span></button>
<button class="mi admin-only"  data-page="transactions"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m8 3-4 4 4 4"/><path d="M4 7h16"/><path d="m16 21 4-4-4-4"/><path d="M20 17H4"/></svg><span>Transactions</span></button>
<button class="mi staff-only"  data-page="stock"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z"/><path d="M12 22V12"/><path d="m3.3 7 8.7 5 8.7-5"/></svg><span>Stock &amp; Products</span></button>
<button class="mi staff-only"  data-page="admin"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/></svg><span>Admins, Resellers &amp; Pricing</span></button>
<button class="mi admin-only"  data-page="backup"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5"/><path d="M3 12a9 3 0 0 0 18 0"/></svg><span>Backup / Restore</span></button>
<div class="drawer-section admin-only">System</div>
<button class="mi admin-only" id="maintSwitch" type="button" onclick="toggleMaintenance()"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg><span>Maintenance</span><em class="state"><b id="maintState">OFF</b></em><i class="tog"></i></button>
<button class="mi logout" type="button" onclick="logout()"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5"/><path d="M21 12H9"/></svg><span>Logout</span></button>
</aside>

<section class="page" id="gloryshop">
<div class="panel"><div class="sec-head"><h2>FFGlory Store</h2><button class="btn" onclick="loadGloryStore()">Refresh</button></div>
<div class="notice">Buy a Glory group using your dashboard wallet. The admin's FFGlory credit balance is private. Your wallet is charged only after a confirmed launch.</div>
<div class="stats"><div class="stat"><small>My wallet</small><strong id="gloryWallet">—</strong></div><div class="stat"><small>Available regions</small><strong id="gloryRegionCount">—</strong></div></div>
<div id="gloryStoreStatus" class="muted">Loading…</div><div id="gloryStoreCards"></div></div>
<div class="panel"><h2>Buy Glory</h2><div class="field"><label>Region</label><select id="gloryBuyRegion"></select></div><div class="field"><label>Clan ID</label><input id="gloryBuyClan" maxlength="40" placeholder="Enter clan ID"></div><div id="gloryBuyPrice" class="muted">Choose a region.</div><button class="btn primary wide" onclick="buyGloryGroup()">Buy & Launch</button><div id="gloryBuyMsg" class="muted"></div></div>
<div class="panel"><div class="sec-head"><h2>My Glory Orders</h2><button class="btn" onclick="loadGloryOrders()">Refresh</button></div><div id="gloryMyOrders" class="muted">Loading…</div></div>
<div class="panel"><div class="sec-head"><h2>My Group Activity & History</h2><button class="btn" onclick="loadGloryActivity()">Refresh</button></div><div id="gloryMyActivity" class="muted">Loading activity…</div></div>
</section>
<section class="page" id="ffglory">
<div class="panel">
 <div class="sec-head"><h2>FFGlory Panel</h2><button class="btn" type="button" onclick="loadFFGlory()">Refresh</button></div>
 <div class="notice">Connected to the FFGlory account configured on the server. This section is admin-only because actions use the account's shared FFGlory credits.</div>
 <div id="ffgStatus" class="muted">Loading FFGlory account…</div>
 <div class="stats" style="margin-top:12px">
  <div class="stat"><small>Basic credits</small><strong id="ffgBasic">—</strong></div>
  <div class="stat"><small>Premium credits</small><strong id="ffgPremium">—</strong></div>
  <div class="stat"><small>Max groups</small><strong id="ffgMax">—</strong></div>
 </div>
</div>
<div class="panel">
 <h2>Launch Glory Group</h2>
 <div class="field"><label>Region</label><select id="ffgRegion"><option value="">Load regions first</option></select></div>
 <div class="field"><label>Clan ID</label><input id="ffgClan" inputmode="numeric" placeholder="Enter Free Fire clan ID"></div>
 <button class="btn primary wide" type="button" onclick="launchFFGloryGroup()">Launch group</button>
 <div class="muted" id="ffgLaunchMsg" style="margin-top:8px"></div>
</div>
<div class="panel">
 <div class="sec-head"><h2>My Glory Groups</h2><button class="btn" type="button" onclick="loadFFGlory()">Refresh groups</button></div>
 <div id="ffgGroups" class="muted">No data loaded.</div>
</div>
<div class="panel">
 <div class="sec-head"><h2>All Reseller Groups & Client Details</h2><button class="btn" type="button" onclick="loadFFGlory()">Refresh status</button></div>
 <div class="notice">Live status is refreshed from FFGlory's List My Groups response. Green means active/running; red means stopped, disabled, deleted, or not reported active.</div>
 <div id="ffgResellerGroups" class="muted">Loading reseller groups…</div>
</div>
<div class="panel">
 <div class="sec-head"><h2>All Group Activity & History</h2><button class="btn" type="button" onclick="loadFFGlory()">Refresh logs</button></div>
 <div id="ffgActivity" class="muted">Loading activity…</div>
</div>
<div class="panel">
 <h2>Create Coupon</h2>
 <div class="grid">
  <div class="field"><label>Basic credits</label><input id="ffgCouponBasic" type="number" min="0" max="100" value="1"></div>
  <div class="field"><label>Premium credits</label><input id="ffgCouponPremium" type="number" min="0" max="20" value="0"></div>
 </div>
 <button class="btn primary" type="button" onclick="createFFGloryCoupon()">Create coupon</button>
 <div class="muted" id="ffgCouponMsg" style="margin-top:8px"></div>
 <div id="ffgCoupons" style="margin-top:12px"></div>
</div>
<div class="panel admin-only"><div class="sec-head"><h2>Region maintenance notice</h2></div><div class="notice">Shown on the Glory store for that region. Leave the message empty to remove it. Use this when a region has no stock.</div><div class="field"><label>Region</label><select id="gloryNoticeRegion"></select></div><div class="field"><label>Message</label><input id="gloryNoticeText" maxlength="300" placeholder="e.g. Stock refilling, back soon"></div><button class="btn primary wide" type="button" onclick="saveGloryNotice()">Save notice</button><div class="muted" id="gloryNoticeMsg"></div></div>
<div class="panel admin-only"><div class="sec-head"><h2>Reseller Store Prices</h2><button class="btn" onclick="loadGloryAdminConfig()">Refresh</button></div><div class="notice">Set reseller prices in Rs and enable or disable regions. Upstream credit balances are shown only to admin.</div><div id="gloryAdminPrices" class="muted">Loading…</div><button class="btn primary wide" onclick="saveGloryAdminConfig()">Save Prices</button><div id="gloryAdminMsg" class="muted"></div><div id="gloryAdminBalance" class="muted"></div></div>
<div class="panel"><h2>Available Regions & Pricing</h2><div id="ffgPricing" class="muted">Loading…</div></div>
</section>

<section class="page active" id="generator">
<div class="panel">
<h2>Key Generator</h2>
<div class="field"><label>Product</label><div class="combo"><input id="productBox" class="combobox" placeholder="Select product" autocomplete="off"><div class="combo-list" id="productList"></div></div></div>
<div class="field"><label>Subscription type</label><div class="combo"><input id="durationBox" class="combobox" placeholder="Select product first" autocomplete="off" disabled><div class="combo-list" id="durationList"></div></div></div>
<div class="field" style="margin-bottom:0"><label>Quantity</label>
<div class="qty-row"><input id="quantity" type="number" min="1" max="20" value="1"><div class="totalsmall">Total <b id="totalSmall">—</b></div></div></div>
<button class="btn primary wide genbtn" id="genBtn" onclick="assignKeys()">Generate Keys</button>
<div class="notice" id="genMsg" style="display:none"></div>
</div>
<div class="panel hidden" id="purchasedPanel">
<div class="mykeys-head"><h2 style="margin:0">Keys from this purchase</h2><div class="mykeys-actions"><button class="btn primary" onclick="copyPurchased()">Copy all</button></div></div>
<div id="purchasedList"></div>
</div>
</section>

<section class="page" id="keys">
<div class="panel">
<div class="mykeys-head"><h2 style="margin:0" id="keysTitle">My Keys</h2><div class="mykeys-actions"><button class="btn primary" onclick="copyAllKeysPage()">Copy all</button></div></div>
<div class="tablewrap"><table><thead><tr><th>Product</th><th>Duration</th><th>Key</th><th>Owner</th><th>Date</th><th></th></tr></thead>
<tbody id="myKeys"></tbody></table></div>
</div>
</section>

<section class="page" id="subres">
<div class="muted" id="subCurHint" style="margin:6px 2px"></div>
<div class="panel"><h2>Create a sub-reseller</h2><div class="field"><label>Username</label><input id="subName" maxlength="30" autocomplete="off"></div><div class="field"><label>Password (6-64 characters)</label><input id="subPass" type="password" autocomplete="new-password"></div><button class="btn primary wide" type="button" onclick="createSubreseller()">Create sub-reseller</button><div class="muted" id="subMsg"></div></div>
<div class="panel"><h2>Send money to a sub-reseller</h2><div class="notice">The money comes out of your wallet.</div><div class="field"><label>Sub-reseller</label><select id="subSendTo"></select></div><div class="field"><label>Amount (<span id="subAmtCur">$</span>)</label><input id="subSendAmt" type="number" min="0" step="0.01"></div><div class="field"><label>Note</label><input id="subSendNote" maxlength="120"></div><button class="btn primary wide" type="button" onclick="sendToSub()">Send money</button></div>
<div class="panel" style="display:none"><h2>Set a sub-reseller price</h2><div class="notice">You can only set prices for your sub-resellers, and never below your cost. Customer prices are not changed here.</div><div class="field"><label>Sub-reseller</label><select id="subPriceWho"></select></div><div class="field"><label>Item</label><select id="subPriceItem" onchange="subPriceFill()"></select></div><div class="field"><label>Price (<span id="subPriceCur">$</span>)</label><input id="subPriceAmt" type="number" min="0" step="0.01"></div><button class="btn primary wide" type="button" onclick="saveSubPrice()">Save price</button><div id="subPriceList" style="margin-top:12px"></div><div class="muted" id="subPriceMsg"></div></div>
<div class="panel"><h2>Like subseller prices (likes only)</h2><div class="notice">Every likes item is listed. Set the price your Like subseller pays for each one. Key and Glory prices are not shown here.</div><div class="field"><label>Sub-reseller</label><select id="lkSub" onchange="loadLkPrices()"></select></div><div id="lkRows"></div></div>
<div class="panel"><h2>My sub-resellers</h2><div id="subList"></div></div>
</section>
<section class="page" id="accounts">
<div class="panel"><h2>Send a notification</h2><div class="notice">Shows in the bell of the people you choose the next time they open the site.</div>
<div class="field"><label>Send to</label><select id="ntTarget" onchange="ntPick()"><option value="all">Everyone</option><option value="customers">All customers</option><option value="resellers">All resellers</option><option value="account">One account</option></select></div>
<div class="field" id="ntAcctWrap" style="display:none"><label>Account</label><select id="ntAcct"></select></div>
<div class="field"><label>Title</label><input id="ntTitle" maxlength="120"></div>
<div class="field"><label>Message</label><textarea id="ntBody" maxlength="400" rows="4" style="width:100%"></textarea></div>
<button class="btn primary wide" type="button" onclick="sendNotice()">Send notification</button><div class="muted" id="ntMsg"></div></div>
<div class="panel"><h2>App logo</h2><div class="notice">This picture is the app icon when someone installs the site. Use a square PNG or JPG, under 300 KB.</div>
<input id="logoFile" type="file" accept="image/png,image/jpeg,image/webp" style="margin:8px 0">
<div class="mykeys-actions"><button class="btn primary" type="button" onclick="saveLogo()">Save logo</button><button class="btn" type="button" onclick="clearLogo()">Use default</button></div><div class="muted" id="logoMsg"></div></div>
<div class="panel"><h2>Download members</h2><div class="notice">Names, roles and emails, as a CSV file you can open in Excel or Google Sheets.</div>
<div class="mykeys-actions"><button class="btn primary" type="button" onclick="downloadExport('resellers')">Resellers (name and email)</button><button class="btn" type="button" onclick="downloadExport('all')">All members</button></div></div>
<div class="panel"><h2>All accounts</h2><div class="notice">Admins, resellers, sub-resellers and customers. Tap View for details.</div><div id="acctRows"></div></div>
<div class="panel" id="acctDetail" style="display:none"></div>
</section>
<section class="page" id="likes">
<div class="panel"><h2>Buy likes</h2><div class="notice">Choose the player UID, server, amount and time. 1 day is a one-time purchase. Longer times are a subscription: likes are sent every day at 04:00 BD time, and the full price is charged now.</div>
<div class="field"><label>Player UID</label><input id="likeUid" inputmode="numeric" maxlength="15" placeholder="7 to 15 digits" oninput="likesUpdateSummary()"></div>
<div class="mykeys-actions" style="margin:-4px 0 10px"><button class="btn" type="button" onclick="likesCheckId()">Check ID</button></div>
<div id="likeCheck" class="notice" style="display:none"></div>
<div class="field"><label>Amount</label><select id="likePack" onchange="likesUpdateSummary()"></select></div>
<div class="field"><label>Time</label><select id="likeDays" onchange="likesUpdateSummary()"></select></div>
<div id="likeSummary" class="notice"></div>
<button id="likeBuyBtn" data-likes-action class="btn primary wide" type="button" onclick="likesSubmit()">Buy likes</button><div class="muted" id="likeMsg"></div></div>
<div class="panel"><h2>Active subscriptions</h2><div id="likeSubs"></div></div>
<div class="panel"><h2>UID history</h2><div class="notice">Likes delivered to a UID, day by day. Days follow the 04:00 BD daily period.</div><div class="field"><label>Player UID</label><input id="histUid" inputmode="numeric" maxlength="15" placeholder="7 to 15 digits"></div><div class="field"><label>Days</label><select id="histDays"><option value="1">1 day</option><option value="7">7 days</option><option value="14">14 days</option><option value="30" selected>30 days</option></select></div><button class="btn primary wide" type="button" onclick="likesHistory()">Show history</button><div id="histOut" style="margin-top:12px"></div></div>
<div class="panel"><h2>My likes orders</h2><div class="field"><label>Search by order ID</label><div class="mykeys-actions"><input id="likeIdSearch" placeholder="e.g. LK7A3F9C21B0" style="flex:1"><button class="btn" type="button" onclick="likesSearchId('likeIdSearch','likeSearchResult')">Search</button></div></div><div id="likeSearchResult"></div><div id="likeOrders"></div></div>
</section>
<section class="page" id="likesadmin">
<div id="likesKpis" class="kpi-grid"></div>
<div class="panel"><h2>Likes — daily report</h2><div class="field"><label>Search by order ID</label><div class="mykeys-actions"><input id="likeIdSearchA" placeholder="e.g. LK7A3F9C21B0" style="flex:1"><button class="btn" type="button" onclick="likesSearchId('likeIdSearchA','likeSearchResultA')">Search</button></div></div><div id="likeSearchResultA"></div><div class="field"><label>Day</label><div class="mykeys-actions"><input id="likesDay" type="date"><button class="btn" type="button" onclick="loadLikesAdmin()">Show</button></div></div><div id="likesTotals" class="notice"></div><div id="likesAdminOrders"></div></div>
<div class="panel"><h2>Active subscriptions</h2><div id="likesAdminSubs"></div></div>
<div class="panel"><h2>API account and members</h2><div class="muted" id="likesApiInfo"></div></div>
<div class="panel"><h2>Likes prices by role</h2><div class="notice">Prices for customers, resellers and sub-resellers. Resellers cannot change these.</div><div id="lpTable"></div><button class="btn primary wide" type="button" onclick="saveLikesPrices()">Save prices and servers</button><div class="muted" id="lpMsg"></div></div>
</section>
<section class="page" id="apiprices">
<div class="panel"><h2>Likes prices</h2><div class="notice">Set each item on its own. Press Save on its row. Resellers cannot change these.</div><div id="apLikes"></div></div>
<div class="panel"><h2>Subscription prices</h2><div class="notice">Each length and likes-per-day amount has its own price for customers and resellers. Sub-resellers get their price from their reseller.</div><div id="apDur"></div><div class="field"><label>Add a length</label><div class="mykeys-actions"><input id="apDurNew" type="number" min="2" max="365" step="1" placeholder="days, e.g. 3" style="width:130px"><select id="apDurPack"><option value="100">100 likes per day</option><option value="200">200 likes per day</option></select><input id="apDurCust" type="number" min="0" step="0.01" placeholder="customer price" style="width:120px"><input id="apDurRes" type="number" min="0" step="0.01" placeholder="reseller price" style="width:120px"><button class="btn" type="button" onclick="addApDuration()">Add</button></div></div></div>
<div class="panel"><h2>Products on or off for everyone</h2><div class="notice">Turning a product off hides it for every customer and reseller and sends them a notification. Turning it on sends a notification too.</div>
<label style="display:flex;gap:8px;align-items:center;margin:6px 0"><input type="checkbox" id="pgGlory" onchange="setProductGlobal('glory',this.checked)"> Glory FF</label>
<label style="display:flex;gap:8px;align-items:center;margin:6px 0"><input type="checkbox" id="pgLikes" onchange="setProductGlobal('likes',this.checked)"> FF Likes</label>
<label style="display:flex;gap:8px;align-items:center;margin:6px 0"><input type="checkbox" id="pgKeys" onchange="setProductGlobal('keys',this.checked)"> Generate keys</label></div>
<div class="panel"><h2>Products for one account</h2><div class="notice">Untick a product to hide it for this account only. Everything is on by default.</div><div class="field"><label>Account</label><div class="mykeys-actions"><select id="paAcct" style="flex:1"></select><button class="btn" type="button" onclick="loadProductAccess()">Load</button></div></div>
<label style="display:flex;gap:8px;align-items:center;margin:6px 0"><input type="checkbox" id="paGlory"> Glory FF</label>
<label style="display:flex;gap:8px;align-items:center;margin:6px 0"><input type="checkbox" id="paLikes"> FF Likes</label>
<label style="display:flex;gap:8px;align-items:center;margin:6px 0"><input type="checkbox" id="paKeys"> Generate keys</label>
<button class="btn primary wide" type="button" onclick="saveProductAccess()">Save for this account</button><div class="muted" id="paMsg"></div></div>
<div class="panel"><h2>Sub-reseller likes prices</h2><div class="notice">Each sub-reseller sees and buys at these prices. Leave a price out to hide that item for the sub-reseller. The reseller can also edit them. Their price cannot go below the reseller cost.</div><div class="field"><label>Sub-reseller</label><div class="mykeys-actions"><select id="apSub" style="flex:1"></select><button class="btn" type="button" onclick="loadApSub()">Load</button></div></div><div id="apSubRows"></div></div>
<div class="panel"><h2>Individual prices for one account</h2><div class="notice">Set a special price for one customer, reseller or sub-reseller. Leave a price blank to use the normal price. These prices apply only to that account.</div><div class="field"><label>Account</label><div class="mykeys-actions"><select id="indivAcct" style="flex:1"></select><button class="btn" type="button" onclick="loadIndiv()">Load</button></div></div><div id="indivRows"></div></div>
<div class="panel"><h2>Glory prices by region</h2><div class="notice">Set each region on its own. Press Save on its row.</div><div id="apGlory"></div></div>
</section>
<section class="page" id="feed">
<div class="panel"><h2>Purchases feed</h2><div class="notice">Glory and likes purchases, newest first. Updates automatically.</div><div id="feedRows"></div></div>
</section>
<section class="page" id="transactions">
<div class="panel">
<div class="mykeys-head">
<div><h2 style="margin:0" id="txTitle">All transactions</h2><div class="muted" id="txSummary"></div></div>
<div class="mykeys-actions"><button class="btn" onclick="filterTx('')">Show all</button></div>
</div>
<div class="tablewrap"><table><thead><tr><th>Time</th><th>Account</th><th>Type</th><th>Product</th><th>Duration</th><th>Qty</th><th>Amount</th><th>By</th><th>Balance</th></tr></thead>
<tbody id="txRows"></tbody></table></div>
</div>
</section>

<section class="page" id="stock">
<div class="grid">
<div class="panel" data-perm="keys">
<h2>Add keys to stock</h2>
<div class="field"><label>Product</label><select id="stockProduct"></select></div>
<div class="field"><label>Subscription</label><select id="stockDuration"></select></div>
<div class="field"><label>Keys (one per line)</label><textarea id="stockInput"></textarea></div>
<button class="btn primary wide" onclick="addStock()">Add to stock</button>
<div class="stats" style="margin-top:12px">
<div class="stat"><small>Total</small><strong id="totalStock">0</strong></div>
<div class="stat"><small>Sold</small><strong id="assignedStock">0</strong></div>
<div class="stat"><small>Available</small><strong id="availableStock">0</strong></div>
</div>
</div>
<div class="panel"><h2>Stock by product</h2><div class="tablewrap"><table><thead><tr><th>Product</th><th>Duration</th><th>Count</th></tr></thead><tbody id="stockRows"></tbody></table></div></div>
</div>
</section>

<section class="page" id="admin">
<div class="panel" data-perm="products"><h2>Products</h2>
<div class="field"><label>New product name</label><div style="display:flex;gap:8px"><input id="newProdName" style="flex:1" placeholder="Product name"><button class="btn primary" onclick="addProduct()">Add</button></div></div>
<div class="tablewrap"><table><thead><tr><th>Name (change and press Enter)</th><th></th></tr></thead><tbody id="prodAdminRows"></tbody></table></div>
</div>

<div class="panel" data-perm="subs"><h2>Product subscriptions &amp; prices</h2>
<div class="notice">Every product has its own subscriptions and prices. Pick a product, then add any time (hours, days, months...) with its price. Another product can have different times and different prices.</div>
<div class="field"><label>Product</label><select id="ppProduct"></select></div>
<div class="field"><label data-curlabel="Add subscription (time + unit + price in %c)">Add subscription (time + unit + price)</label>
<div style="display:flex;gap:8px;flex-wrap:wrap"><input id="newDurAmt" type="number" min="1" max="9999" value="1" style="flex:1;min-width:70px"><select id="newDurUnit" style="flex:1;min-width:90px"></select><input id="ppPrice" type="number" min="0" step="0.01" placeholder="Price" style="flex:1;min-width:90px"></div><div class="muted" id="ppPricePreview" style="margin-top:6px"></div></div>
<button class="btn primary wide" onclick="addProductSub()">Add subscription</button>
<div class="tablewrap" style="margin-top:12px"><table><thead><tr><th>Subscription</th><th data-curlabel="Price (%c) - change and press Enter">Price - change and press Enter</th><th></th></tr></thead><tbody id="ppRows"></tbody></table></div>
</div>

<div class="panel hidden" id="resellerDetail"></div>
<div class="panel" data-perm="resellers"><h2>Accounts</h2>
<div class="stats">
<div class="stat"><small>Logins</small><strong id="resellerCount">0</strong></div>
<div class="stat"><small>Total balance</small><strong id="resellerCoins">Rs 0</strong></div>
<div class="stat"><small>Stock</small><strong id="adminStockCount">0</strong></div>
</div>
<div class="tablewrap"><table><thead><tr><th>Username (click to open details)</th><th>Balance</th><th></th></tr></thead><tbody id="resellerRows"></tbody></table></div>
</div>

<div class="grid">
<div class="panel" data-perm="resellers"><h2>Create reseller login</h2>
<div class="field"><label>Username</label><input id="newResellerName"></div>
<div class="field"><label>Password</label><input id="newResellerPass" type="password"></div>
<div class="field"><label data-curlabel="Starting balance (%c)">Starting balance</label><input id="newResellerCoins" type="number" min="0" step="0.01" value="0"></div>
<button class="btn primary wide" onclick="createReseller()">Create login</button>
</div>
<div class="panel" data-perm="balance"><h2>Add / remove balance</h2>
<div class="field"><label>Account</label><select id="coinReseller"></select></div>
<div class="field"><label data-curlabel="Amount (%c)">Amount</label><input id="coinAmount" type="number" min="0.01" step="0.01"></div>
<div class="field"><label>Note (optional)</label><input id="coinNote" placeholder="e.g. Bank transfer"></div>
<div style="display:flex;gap:8px"><button class="btn primary" style="flex:1" onclick="changeCoins('add')">Add</button><button class="btn danger" style="flex:1" onclick="changeCoins('remove')">Remove</button></div>
</div>
</div>

<div class="grid">
<div class="panel" data-perm="prices"><h2>Individual pricing</h2>
<div class="field"><label>Reseller</label><select id="priceReseller"></select></div>
<div class="field"><label>Product</label><select id="priceProduct"></select></div>
<div class="field"><label>Subscription</label><select id="priceDurationAdmin"></select></div>
<div class="field"><label data-curlabel="Product price (%c)">Product price</label><div style="display:flex;gap:8px"><input id="priceAmount" type="number" min="0" step="0.01" placeholder="Enter price"></div><div class="muted" id="priceAmountPreview" style="margin-top:6px"></div></div>
<button class="btn primary wide" onclick="saveIndividualPrice()">Save price</button>
<div class="notice" id="priceList"></div>
</div>
<div class="panel admin-only"><h2>Admin account</h2>
<div class="field"><label>Username</label><input id="accName"></div>
<div class="field"><label>Current password</label><input id="accCur" type="password"></div>
<div class="field"><label>New password (optional)</label><input id="accNew" type="password"></div>
<button class="btn primary wide" onclick="saveAccount()">Save account</button>
<div class="muted" id="accMsg" style="margin-top:8px"></div>
</div>
</div>

<div class="grid">
<div class="panel admin-only"><h2>Create another admin login</h2>
<div class="field"><label>Admin username</label><input id="newAdminName" maxlength="60"></div>
<div class="field"><label>Role</label><select id="newAdminRole"><option value="admin">Admin (full access)</option><option value="financial">Financial admin (limited)</option></select></div><div class="field"><label>Password (at least 6 characters)</label><input id="newAdminPass" type="password"></div>
<button class="btn primary wide" onclick="createAdmin()">Create admin</button>
<div class="muted" id="adminCreateMsg" style="margin-top:8px"></div>
</div>
<div class="panel admin-only"><h2>Wallet and support settings</h2>
<div class="field"><label>Payment instructions shown to resellers</label><textarea id="adminPaymentInstructions" placeholder="Bank account / eZ Cash details and payment instructions"></textarea></div>
<div class="field"><label>Support email shown to resellers</label><input id="adminSupportEmail" type="email" placeholder="support@example.com"></div>
<button class="btn primary wide" onclick="savePortalSettings()">Save settings</button>
<div class="muted" id="portalSettingsMsg" style="margin-top:8px"></div>
</div>
</div>
<div class="panel admin-only"><h2>Change user role</h2><div class="notice">Switch a customer to reseller, or back. The user is signed out and signs in again to see the new view.</div>
<div class="field"><label>User</label><select id="roleUser"></select></div>
<div class="field"><label>New role</label><select id="roleNew"><option value="reseller">Reseller</option><option value="customer">Customer</option></select></div>
<button class="btn primary wide" type="button" onclick="changeRole()">Change role</button>
<div class="muted" id="roleMsg" style="margin-top:8px"></div></div>
<div class="panel admin-only"><h2>Financial admin permissions</h2><div class="notice">Choose what financial admins can do. Full admins always have access to everything.</div><label style="display:flex;align-items:center;gap:10px;margin:10px 0"><input type="checkbox" id="fp-products" style="width:auto;margin:0" onchange="this.dataset.dirty=1"> Products: add, rename, delete</label><label style="display:flex;align-items:center;gap:10px;margin:10px 0"><input type="checkbox" id="fp-subs" style="width:auto;margin:0" onchange="this.dataset.dirty=1"> Subscriptions &amp; prices: add, edit, delete</label><label style="display:flex;align-items:center;gap:10px;margin:10px 0"><input type="checkbox" id="fp-keys" style="width:auto;margin:0" onchange="this.dataset.dirty=1"> Keys: add to stock</label><label style="display:flex;align-items:center;gap:10px;margin:10px 0"><input type="checkbox" id="fp-resellers" style="width:auto;margin:0" onchange="this.dataset.dirty=1"> Reseller logins: create and delete</label><label style="display:flex;align-items:center;gap:10px;margin:10px 0"><input type="checkbox" id="fp-balance" style="width:auto;margin:0" onchange="this.dataset.dirty=1"> Reseller balances: add / remove</label><label style="display:flex;align-items:center;gap:10px;margin:10px 0"><input type="checkbox" id="fp-prices" style="width:auto;margin:0" onchange="this.dataset.dirty=1"> Individual reseller pricing</label><button class="btn primary wide" type="button" onclick="saveFinPerms()">Save permissions</button></div><div class="panel admin-only"><h2>Dashboard colours</h2><div class="notice">Only admins can change these. The new colours show for every user, including the login page.</div><div id="themeRows"></div><button class="btn primary wide" type="button" onclick="saveServerTheme()">Save colours for everyone</button><button class="btn wide" type="button" onclick="resetServerTheme()" style="margin-top:8px">Reset to default</button></div><div class="panel admin-only"><h2>Admin accounts</h2><div id="adminUsersRows"></div></div>
</section>

<section class="page" id="backup">
<div class="panel"><h2>Backup</h2>
<p class="muted" style="margin:0 0 12px">Download one file with all accounts, passwords, products, prices, stock, keys and transactions.</p>
<button class="btn primary" onclick="downloadBackup()">Download backup</button>
</div>
<div class="panel"><h2>Restore</h2>
<p class="muted" style="margin:0 0 12px">Choose a backup file. Its accounts, prices, stock and transactions are added back or updated.</p>
<div class="field"><input type="file" id="restoreFile" accept="application/json,.json,.gz,application/gzip"></div>
<button class="btn primary" onclick="restoreBackup()">Restore backup</button>
<div class="muted" id="restoreMsg" style="margin-top:10px"></div>
</div>
</section>

<section class="page" id="mydash">
<div class="panel">
<h2>My dashboard</h2><div class="muted" id="mdRole" style="margin-bottom:10px"></div>
<div class="md-stats">
<div class="md-card"><span>Spent this week</span><b id="mdWeek">—</b></div>
<div class="md-card"><span>Orders this week</span><b id="mdOrders">—</b></div>
<div class="md-card"><span>Total spent</span><b id="mdTotal">—</b></div>
<div class="md-card"><span>Top-ups added</span><b id="mdTopups">—</b></div>
<div class="md-card"><span>Pending top-ups</span><b id="mdPending">—</b></div>
<div class="md-card"><span>Wallet balance</span><b id="mdBal">—</b></div>
</div></div>
<div class="panel"><h2>Spending · last 7 days</h2><div class="md-bars" id="mdBars"></div></div>
<div class="panel"><h2>All activity</h2>
<div class="md-filter"><button class="btn md-f active" data-f="all">All</button><button class="btn md-f" data-f="spend">Spending</button><button class="btn md-f" data-f="topup">Top-ups</button><button class="btn md-f" data-f="refund">Refunds</button></div>
<div id="mdList"></div></div>
</section>
<section class="page" id="profile">
<div class="panel">
<h2>My profile</h2>
<div class="profile-head"><div class="avatar" id="profAvatarBig"></div><div><b id="profShowName" style="font-size:17px;color:#fff"></b><div class="muted" id="profShowRole"></div></div></div>
<div class="field"><label>Username</label><input id="profName" maxlength="30"></div>
<div class="field"><label>Email</label><input id="profEmail" type="email" maxlength="120" placeholder="you@example.com"></div>
<div class="field"><label>Profile picture</label>
<label class="drop" style="min-height:100px"><input id="profPic" type="file" accept="image/*" onchange="profFile()"><img id="profPreview" alt="Picture preview"><span class="drop-t"><b>Tap to choose a picture</b><small>Any image. It is resized automatically.</small></span></label>
<button class="btn" type="button" onclick="profRemovePic()" style="margin-top:8px">Remove picture</button></div>
</div>
<div class="panel"><h2>Change password</h2><div class="notice">Leave blank to keep your current password.</div>
<div class="field"><label>New password (at least 6 characters)</label><input id="profNew" type="password" autocomplete="new-password"></div></div>
<div class="panel"><h2>Personal Discord webhook</h2><div class="notice">Your own Discord channel. You get your wallet changes, purchases and site on/off notices there. Type OFF to remove it.</div><div class="field"><label>Webhook link</label><input id="profHook" placeholder="https://discord.com/api/webhooks/..." autocomplete="off"></div></div>
<div class="panel"><h2>Confirm changes</h2>
<div class="field">
<button class="btn primary wide" type="button" onclick="saveProfile()">Save profile</button>
<div class="muted" id="profMsg" style="margin-top:8px"></div></div>
</section>
<section class="page" id="account">
<div class="panel"><h2>Change my password</h2>
<div class="field"><label>Current password</label><input id="myCurPass" type="password"></div>
<div class="field"><label>New password (at least 6 characters)</label><input id="myNewPass" type="password"></div>
<button class="btn primary wide" onclick="saveMyPassword()">Save password</button>
<div class="muted" id="myPassMsg" style="margin-top:8px"></div>
</div>
</section>

<section class="page" id="vps"><div class="vps-tabs"><button class="vps-tab active" type="button" data-vtab="buy" onclick="vpsTab('buy')">Create New VPS</button><button class="vps-tab" type="button" data-vtab="panel" onclick="vpsTab('panel')">My VPS</button><button class="vps-tab admin-only" type="button" data-vtab="manage" onclick="vpsTab('manage')">Manage VPS</button></div><div id="vpsBuy"><div class="vps-head"><span class="vps-kicker">Isolated VPS account &middot; Provisioning</span><h2 style="margin:12px 0 6px">Create a VPS account</h2><p class="muted" style="margin:0">Each VPS gets its own username and password, separate from your wallet.</p><div class="vps-wallet">Wallet: <b id="vpsWallet">Rs 0</b></div></div><div class="panel"><div class="vps-step"><span class="vps-num">1</span><div><b>VPS credentials</b><div class="muted">Use this username and password to log in to your VPS panel.</div></div></div><div class="field"><label>VPS username</label><input id="vpsUser" placeholder="e.g. my_bot_panel" autocomplete="off" oninput="vpsRefreshUI()"><div class="muted">3-24 characters: lowercase letters, numbers, _ or -</div></div><div class="field"><label>VPS password</label><input id="vpsPass" type="password" placeholder="At least 6 characters" autocomplete="new-password"></div></div><div class="panel"><div class="vps-step"><span class="vps-num">2</span><div><b>Number of app slots</b><div class="muted">Each slot runs one independent 24/7 app or bot.</div></div></div><div class="vps-slots" id="vpsSlots"></div></div><div class="panel"><div class="vps-step"><span class="vps-num">3</span><div><b>RAM per app</b><div class="muted">Choose the memory for each app (30-day cycle).</div></div></div><div id="vpsRam"></div></div><div class="panel"><div class="vps-step"><span class="vps-num">4</span><div><b>Duration</b><div class="muted">Price is charged per month.</div></div></div><div class="field"><select id="vpsMonths" onchange="vpsRefreshUI()"><option value="1">1 month</option><option value="2">2 months</option><option value="3">3 months</option><option value="4">4 months</option><option value="5">5 months</option><option value="6">6 months</option><option value="7">7 months</option><option value="8">8 months</option><option value="9">9 months</option><option value="10">10 months</option><option value="11">11 months</option><option value="12">12 months</option></select></div></div><div class="panel vps-summary"><h3>Order summary</h3><div class="vps-row"><span>Action</span><b>New VPS account</b></div><div class="vps-row"><span>VPS username</span><b id="vpsSumUser">&ndash;</b></div><div class="vps-row"><span>App slots</span><b id="vpsSumSlots">1 slot(s)</b></div><div class="vps-row"><span>RAM per app</span><b id="vpsSumRam">&ndash;</b></div><div class="vps-row"><span>Duration</span><b id="vpsSumMonths">1 month</b></div><div class="vps-row"><span>Price per app / month</span><b id="vpsSumPer">&ndash;</b></div><div class="vps-total-big"><span>Total cost</span><b id="vpsTotal">Rs 0</b></div><div class="vps-row"><span>Your wallet</span><b id="vpsSumWallet">Rs 0</b></div><div class="vps-row"><span>Balance after</span><b id="vpsSumAfter">Rs 0</b></div><button class="btn primary wide" id="vpsSubmitBtn" type="button" onclick="vpsSubmit()" style="margin-top:12px">Create VPS</button><div class="muted vps-fine">Provisioned after admin approval. Isolated from your main wallet.</div></div></div><div id="vpsPanelTab" style="display:none"><div class="vps-grid" id="vpsMine"></div></div><div id="vpsManage" style="display:none"><div class="panel"><h2>App slot options</h2><div class="field"><label>Slot counts (comma separated)</label><input id="vpsSlotsIn" placeholder="1,2,3,5,10"></div></div><div class="panel"><h2>RAM tiers and prices</h2><div id="vpsAdminRam"></div><div class="vps-addrow"><input id="vpsNewLabel" placeholder="Label e.g. 2 GB"><input id="vpsNewVal" type="number" placeholder="Size"><select id="vpsNewUnit"><option>MB</option><option>GB</option></select><input id="vpsNewPrice" type="number" placeholder="Reseller Rs per app / month"><input id="vpsNewCPrice" type="number" placeholder="Customer Rs per app / month"></div><button class="btn" type="button" onclick="vpsAddTier()">Add RAM tier</button></div><div class="panel"><button class="btn primary wide" type="button" onclick="vpsSaveConfig()">Save slots, RAM and prices</button></div><div class="panel"><h2>VPS panel link</h2><div class="field"><input id="vpsPanelUrlIn" placeholder="https://..."></div><button class="btn primary wide" type="button" onclick="vpsSaveUrl()">Save link</button></div><div class="panel"><h2>Customer VPS orders</h2><div id="vpsAdminOrders"></div></div></div></section>
<section class="page" id="topup">
<div class="buyer-only">
<div class="wallet-hero">
<div class="wh-row"><span class="wh-label">Wallet balance</span><span class="wh-badge" id="walletCurBadge">LKR</span></div>
<div class="wh-amt" id="walletAmt">Rs 0</div>
<div class="wh-stats"><div><small>Pending</small><b id="walletPending">Rs 0</b></div><div><small>Approved</small><b id="walletApproved">Rs 0</b></div><div><small>Keys bought</small><b id="walletKeys">0</b></div></div>
</div>
<div class="panel" id="topupRequestPanel">
<h2>Add money to wallet</h2>
<div class="pay-info"><div class="pi-head"><span>How to pay</span><button class="mini" type="button" onclick="copyPayInfo()">Copy</button></div><div class="pi-body" id="paymentInstructions">Admin payment instructions will appear here.</div></div>
<div class="field"><label data-curlabel="Amount to add (%c)">Amount to add</label><input id="topupAmount" class="amt-input" type="number" inputmode="decimal" min="0" step="0.01" placeholder="0"><div class="chips" id="quickAmts"></div></div>
<div class="field"><label>Payment method</label><div class="chips" id="methodChips" style="margin-top:0"><button type="button" class="chip on" data-m="Bank transfer">Bank transfer</button><button type="button" class="chip" data-m="eZ Cash">eZ Cash</button><button type="button" class="chip" data-m="mCash">mCash</button><button type="button" class="chip" data-m="Other">Other</button></div><input type="hidden" id="topupMethod" value="Bank transfer"></div>
<div class="field"><label>Reference / sender name (optional)</label><input id="topupReference" maxlength="120" placeholder="Reference number or sender name"></div>
<div class="field"><label>Payment screenshot</label><label class="drop" id="dropZone"><input id="topupProof" type="file" accept="image/*"><img id="dropPreview" alt="Screenshot preview"><span class="drop-t"><svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/></svg><b>Tap to upload screenshot</b><small>JPG or PNG, up to 5 MB</small></span><small id="dropName"></small></label></div>
<button class="btn primary wide" onclick="submitTopup()">Send top-up request</button>
<p class="muted center" style="margin:12px 0 0">Your wallet is credited after the admin checks your payment and approves it.</p>
</div>
<div class="panel"><h2>My top-up requests</h2><div id="myTopupRows"></div></div>
</div>
<div class="admin-only">
<div class="panel" id="topupAdminPanel">
<div class="sec-head"><h2>Top-up requests<span class="count-dot" id="topupPendingDot" style="display:none">0</span></h2><div class="range" id="topupFilter"><button type="button" class="chip on" data-f="pending">Pending</button><button type="button" class="chip" data-f="all">All</button></div></div>
<div class="muted" style="margin-bottom:6px">Check the screenshot before approving.</div>
<div id="topupAdminRows"></div>
</div>
</div>
</section>


<section class="page" id="support">
<div class="panel reseller-only">
<h2>Contact support</h2><div class="muted" id="supportContact"></div>
<div class="field"><label>Subject</label><input id="ticketSubject" maxlength="100" placeholder="What do you need help with?"></div>
<div class="field"><label>Category</label><select id="ticketCategory"><option>Payment / Wallet</option><option>Key generation</option><option>Product / Price</option><option>Login issue</option><option>Other</option></select></div>
<div class="field"><label>Message</label><textarea id="ticketMessage" maxlength="3000" placeholder="Describe the issue"></textarea></div>
<button class="btn primary" onclick="createTicket()">Send to admin</button>
</div>
<div class="panel"><h2 id="supportListTitle">Support messages</h2><div id="supportTicketRows"></div></div>
</section>

<section class="page" id="analytics">
<div class="sec-head" style="margin-bottom:12px"><h2 style="font-size:19px">Analytics</h2><div class="range" id="anRange"><button type="button" class="chip" data-days="1">Today</button><button type="button" class="chip" data-days="7">7 days</button><button type="button" class="chip on" data-days="30">30 days</button><button type="button" class="chip" data-days="90">90 days</button></div></div>
<div id="anBody"><div class="empty">Loading…</div></div>
</section>

<section class="page" id="discord">
<div class="panel">
<h2>Discord alerts</h2>
<p class="muted" style="margin:0 0 16px">Paste two Discord webhook links. The dashboard posts to them automatically, using Sri Lanka time. Keys are never sent.</p>
<div class="hook-row"><div class="field" style="margin-bottom:0"><label>1 · Payments &amp; orders link</label><input id="hookOrders" type="url" autocomplete="off" placeholder="https://discord.com/api/webhooks/..."></div>
<div class="hint">Key purchases (user, product, price), top-up requests, approvals, balance changes, support tickets, maintenance.</div>
<button class="btn" type="button" onclick="testDiscord('orders')">Send test</button></div>
<div class="hook-row"><div class="field" style="margin-bottom:0"><label>2 · Online activity link</label><input id="hookOnline" type="url" autocomplete="off" placeholder="https://discord.com/api/webhooks/..."></div>
<div class="hint">Who logs in, who comes back online, logouts and failed login attempts.</div>
<button class="btn" type="button" onclick="testDiscord('online')">Send test</button></div>
<div class="hook-row"><div class="field" style="margin-bottom:0"><label>3 · Backup link (dashboard storage)</label><input id="hookBackup" type="url" autocomplete="off" placeholder="https://discord.com/api/webhooks/..."></div></div>
<div class="field"><label>Send backup every (hours)</label><input id="backupHours" type="number" min="0.5" max="168" step="0.5" value="2"></div>
<button class="btn" type="button" onclick="backupNow()">Send backup now</button>
<button class="btn primary wide" type="button" onclick="saveBackupSchedule()">Save backup schedule</button>
<button class="btn primary wide" type="button" onclick="saveDiscord()">Save links</button>
<div class="muted" id="discordMsg" style="margin-top:10px"></div>
</div>
</section>

<section class="page" id="downloads">
<div class="panel admin-only">
<h2>Add download</h2>
<div class="field"><label>Product name</label><input id="downloadProduct" maxlength="80" placeholder="Product"></div>
<div class="field"><label>Download title</label><input id="downloadTitle" maxlength="120" placeholder="File or link name"></div>
<div class="field"><label>External link (optional)</label><input id="downloadUrl" type="url" placeholder="https://..."></div>
<div class="field"><label>Upload file (optional, max 8 MB)</label><input id="downloadFile" type="file"></div>
<div class="muted">Add an external link or upload a file. At least one is required.</div>
<button class="btn primary wide" onclick="addDownload()">Save download</button>
</div>
<div class="panel"><h2>Available downloads</h2><div id="downloadRows"></div></div>
</section>

<footer>SHADOWXCHEATZZ • RESELLER DASHBOARD</footer>
</div></div>
<div class="maint" id="maintScreen"><div class="big">🛠️</div><h1>Under Maintenance</h1><p>The site is being updated. Please wait. This screen will close by itself when maintenance is over.</p><button class="btn" onclick="logout()">Logout</button></div>
<div class="toast" id="toast"></div>

<script>
const $=id=>document.getElementById(id);
const SESSION_KEY='ffg_session';
let token='', S=null, current=null, txFilter='', purchased=[], expiryTimer=null;
let genProd='', genDur='', generating=false, purchasedInfo={product:'',duration:''};
const RATE=350;
let CUR=(()=>{try{return localStorage.getItem('ffg_cur')==='USD'?'USD':'LKR'}catch(e){return 'LKR'}})();
const rnd2=n=>Math.round(Number(n||0)*100)/100;
const toDisp=usd=>CUR==='LKR'?Number(usd||0)*RATE:Number(usd||0);
const fromDisp=v=>{const n=Number(v);if(!isFinite(n))return 0;return Math.round((CUR==='LKR'?n/RATE:n)*1e6)/1e6};
const dispNum=usd=>String(rnd2(toDisp(usd)));
function money(n){
  const v=rnd2(toDisp(n));
  if(CUR==='LKR')return 'Rs '+v.toLocaleString('en-US',{minimumFractionDigits:Number.isInteger(v)?0:2,maximumFractionDigits:2});
  return '$'+v.toFixed(2);
}
const fmtTime=t=>{try{return new Date(t).toLocaleString()}catch(e){return t}};
const UNIT_LABELS={Hour:'Hour(s)',Day:'Day(s)',Month:'Month(s)',Year:'Year(s)',Lifetime:'Lifetime'};
const TYPE_LABELS={purchase:'Key purchase',topup:'Balance added',deduct:'Balance removed'};
function safe(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function toast(s){const t=$('toast');t.textContent=s;t.classList.add('show');clearTimeout(t._h);t._h=setTimeout(()=>t.classList.remove('show'),2600)}
async function api(path,body,method){
  const opts={method:method||(body!==undefined?'POST':'GET'),headers:{'Content-Type':'application/json','X-Token':token}};
  if(body!==undefined)opts.body=JSON.stringify(body);
  let r;try{r=await fetch(path,opts)}catch(e){return {ok:false,status:0,data:{error:'Network error. Try again.'}}}
  let data={};try{data=await r.json()}catch(e){}
  return {ok:r.ok,status:r.status,data};
}
async function apiForm(path,form,method='POST'){
  let r;try{r=await fetch(path,{method,headers:{'X-Token':token},body:form})}catch(e){return {ok:false,status:0,data:{error:'Network error. Try again.'}}}
  let data={};try{data=await r.json()}catch(e){}
  return {ok:r.ok,status:r.status,data};
}
function copyTextValue(value){
  const done=()=>toast('Copied to clipboard.');
  if(navigator.clipboard&&window.isSecureContext)return navigator.clipboard.writeText(value).then(done).catch(()=>manualCopy(value));
  manualCopy(value);
}
function manualCopy(value){
  try{const a=document.createElement('textarea');a.value=value;a.style.position='fixed';a.style.opacity='0';document.body.appendChild(a);a.select();const ok=document.execCommand('copy');a.remove();toast(ok?'Copied to clipboard.':'Copy unavailable. Select and copy manually.')}
  catch(e){toast('Copy unavailable. Select and copy manually.')}
}

/* session: stays logged in for 2 hours */
function saveSession(t,role,name,seconds){
  localStorage.setItem(SESSION_KEY,JSON.stringify({token:t,role,name,expires:Date.now()+seconds*1000}));
}
function loadSession(){
  try{const s=JSON.parse(localStorage.getItem(SESSION_KEY)||'null');if(!s||Date.now()>s.expires){localStorage.removeItem(SESSION_KEY);return null}return s}catch(e){return null}
}
function clearSession(){localStorage.removeItem(SESSION_KEY);clearTimeout(expiryTimer)}
function armExpiry(expires){
  clearTimeout(expiryTimer);
  expiryTimer=setTimeout(()=>{toast('Your session ended. Please sign in again.');logout()},Math.max(0,expires-Date.now()));
}
function showLogin(){
  if(typeof syncFloating==='function')syncFloating();
  $('maintScreen').classList.remove('show');
  $('app').style.display='none';$('app').classList.remove('entering');
  const ls=$('loginScreen');ls.classList.remove('leaving');ls.style.display='grid';
}
function enterApp(animate){if(animate)welcomeSplash(current&&current.name);
  const ls=$('loginScreen');
  const show=()=>{
    ls.style.display='none';ls.classList.remove('leaving');
    const app=$('app');app.style.display='block';
    if(animate){app.classList.add('entering');setTimeout(()=>app.classList.remove('entering'),600)}
    document.querySelectorAll('.admin-only').forEach(x=>x.style.display=current.role==='admin'?'':'none');
    document.querySelectorAll('.reseller-only').forEach(x=>x.style.display=current.role==='reseller'?'':'none');
    if(S.sub)document.querySelectorAll('[data-page="subres"]').forEach(x=>x.style.display='none');
    document.querySelectorAll('.buyer-only').forEach(x=>x.style.display=(current.role==='reseller'||current.role==='customer')?'':'none');
    $('myKeysSettingsBtn').style.display='';
    showPage(current.role==='customer'?'gloryshop':'generator');
  };
  if(animate&&ls.style.display!=='none'){ls.classList.add('leaving');setTimeout(show,340)}else show();
}
async function logout(){
  if(token)await api('/api/logout',{});
  token='';current=null;S=null;purchased=[];txFilter='';
  clearSession();$('myKeysMenu').classList.remove('open');
  showLogin();
}
function toggleSettingsMenu(force){
  const menu=$('settingsMenu'),backdrop=$('settingsBackdrop');
  const open=typeof force==='boolean'?force:!menu.classList.contains('open');
  menu.classList.toggle('open',open);backdrop.classList.toggle('open',open);
  document.body.style.overflow=open?'hidden':'';
}
document.addEventListener('keydown',e=>{if(e.key==='Escape')toggleSettingsMenu(false)});
function showPage(id){
  document.querySelectorAll('#nav button[data-page]').forEach(b=>b.classList.toggle('active',b.dataset.page===id));
  document.querySelectorAll('#settingsMenu button[data-page]').forEach(b=>b.classList.toggle('active',b.dataset.page===id));
  document.querySelectorAll('.page').forEach(p=>p.classList.toggle('active',p.id===id));
  toggleSettingsMenu(false);
  if(id==='transactions'&&!txFilter)renderTx();
  if(id==='topup')renderTopups();if(id==='vps')renderVps();
  if(id==='support')renderSupport();
  if(id==='profile')loadProfile();
  if(id==='mydash')loadMyDash();
  if(id==='downloads')renderDownloads();
  if(id==='analytics')loadAnalytics();
  if(id==='discord')renderDiscord();
  if(id==='ffglory')loadFFGlory();
  if(id==='subres')loadSubs();
  if(id==='accounts'){loadAccounts();loadNtAccounts();ntPick()}
  if(id==='likes')loadLikes();
  if(id==='likesadmin')loadLikesAdmin();
  if(id==='feed'&&current&&current.role==='admin')loadFeed();
  checkEmailGate();
  if(id==='apiprices'){loadApiPrices();loadIndivAccounts();loadPaAccounts();loadProductGlobal();loadApSubAccounts()}
  applyProductAccess();
  if(id==='gloryshop'){loadGloryStore();loadGloryOrders();loadGloryActivity();}
}
document.querySelectorAll('#nav button[data-page],#settingsMenu button[data-page]').forEach(b=>b.addEventListener('click',()=>showPage(b.dataset.page)));

$('loginForm').addEventListener('submit',async e=>{
  e.preventDefault();
  const button=$('loginSubmit'),loader=$('loginLoading');
  button.disabled=true;button.textContent='SIGNING IN...';loader.classList.add('show');
  try{
    const r=await api('/api/login',{name:$('loginName').value.trim(),pass:$('loginPass').value});
    if(!r.ok){toast(r.data.error||'Incorrect username or password.');return;}
    token=r.data.token;current={role:r.data.role,name:r.data.name};
    saveSession(token,current.role,current.name,r.data.expiresIn||7200);
    armExpiry(Date.now()+(r.data.expiresIn||7200)*1000);
    $('loginPass').value='';
    if(await refresh(false))enterApp(true);
    else toast('Could not open the dashboard. Please try again.');
  }catch(err){console.error(err);toast('Could not sign in. Please try again.')}
  finally{if($('loginScreen').style.display!=='none'){button.disabled=false;button.textContent='SIGN IN →';loader.classList.remove('show')}}
});
$('loginPass').addEventListener('keydown',e=>{});

async function refresh(silent){
  const r=await api('/api/state');
  if(r.status===401){if(!silent)toast('Your session ended. Please sign in again.');if(!silent||!token)return false;clearSession();showLogin();return false}
  if(!r.ok){if(!silent)toast(r.data.error||'Could not load data.');return false}
  S=r.data;current={role:S.role,name:S.name};
  try{render()}catch(err){console.error('render',err)}
  return true;
}

/* product + price helpers */
function priceFor(prices,product,duration){
  const v=(prices||{})[product+'|'+duration];
  if(v!==undefined)return Number(v);
  const p=(S&&S.productPrices||[]).find(x=>x.product===product&&x.duration===duration);
  return p?Number(p.price):null;
}
const fmtPrice=v=>v===null||v===undefined?'Not set':money(v);
function subsFor(product,prices){
  const set=new Set((S.productSubs||{})[product]||[]);
  Object.keys(prices||{}).forEach(k=>{if(k.startsWith(product+'|'))set.add(k.slice(product.length+1))});
  return S.durations.filter(d=>set.has(d));
}
function fillDur(id,labels){
  const el=$(id),v=el.value;
  el.innerHTML=labels.length?labels.map(d=>'<option value="'+safe(d)+'">'+safe(d)+'</option>').join(''):'<option value="">No subscription</option>';
  if(labels.includes(v))el.value=v;
}
function refreshDurSelects(){
  fillDur('stockDuration',subsFor($('stockProduct').value,null));
  fillDur('priceDurationAdmin',subsFor($('priceProduct').value,null));
}
function fillSelects(){
  const prodOpts=S.products.map(p=>'<option value="'+safe(p)+'">'+safe(p)+'</option>').join('');
  ['stockProduct','priceProduct'].forEach(id=>{const el=$(id),v=el.value;el.innerHTML=prodOpts;if(S.products.includes(v))el.value=v});
  refreshDurSelects();
  syncCombos();
  const un=$('newDurUnit'),uv=un.value;
  un.innerHTML=(S.units||[]).map(u=>'<option value="'+u+'">'+UNIT_LABELS[u]+'</option>').join('');
  un.value=uv||'Day';
}
function updatePrice(){
  if(!S||generating)return;
  const btn=$('genBtn');
  const price=(genProd&&genDur)?priceFor(S.prices,genProd,genDur):null;
  const qty=Math.max(1,Math.min(20,Number($('quantity').value)||1));
  if(price===null){$('totalSmall').textContent='—';btn.disabled=true;return}
  btn.disabled=false;
  $('totalSmall').textContent=money(price*qty);
}
/* searchable boxes: tap, search, pick */
function makeCombo(boxId,listId,getOpts,onPick){
  const box=$(boxId),list=$(listId);let timer;
  const draw=f=>{
    const q=(f||'').trim().toLowerCase(),all=getOpts();
    const m=all.filter(o=>o.toLowerCase().includes(q));
    list.innerHTML=m.length?m.map(o=>'<div class="combo-item" data-v="'+safe(o)+'">'+safe(o)+'</div>').join(''):'<div class="combo-empty">'+(all.length?'No match':'Nothing available')+'</div>';
  };
  const open=()=>{if(box.disabled)return;draw('');list.classList.add('open')};
  const close=()=>list.classList.remove('open');
  box.addEventListener('focus',()=>{clearTimeout(timer);box.select();open()});
  box.addEventListener('click',()=>{if(!list.classList.contains('open'))open()});
  box.addEventListener('input',()=>{draw(box.value);list.classList.add('open')});
  let touching=false;list.addEventListener('touchstart',()=>{touching=true;clearTimeout(timer)},{passive:true});list.addEventListener('touchend',()=>{touching=false;timer=setTimeout(()=>{if(document.activeElement!==box){close();box.value=box._v||''}},350)},{passive:true});box.addEventListener('blur',()=>{timer=setTimeout(()=>{if(touching)return;close();box.value=box._v||''},200)});
  list.addEventListener('mousedown',e=>e.preventDefault());
  list.addEventListener('click',e=>{
    const it=e.target.closest('.combo-item');if(!it)return;
    box._v=it.dataset.v;box.value=it.dataset.v;close();box.blur();onPick(it.dataset.v);
  });
  return {set(v){if(document.activeElement===box)return;box._v=v||'';box.value=v||''}};
}
const prodCombo=makeCombo('productBox','productList',()=>S?S.products:[],v=>{genProd=v;genDur='';syncCombos();updatePrice()});
const durCombo=makeCombo('durationBox','durationList',()=>(S&&genProd)?subsFor(genProd,S.prices):[],v=>{genDur=v;updatePrice()});
function syncCombos(){
  if(!S)return;
  if(genProd&&!S.products.includes(genProd))genProd='';
  if(genDur&&!subsFor(genProd,S.prices).includes(genDur))genDur='';
  prodCombo.set(genProd);durCombo.set(genDur);
  $('durationBox').disabled=!genProd;
  $('durationBox').placeholder=genProd?'Select subscription':'Select product first';
}
$('quantity').addEventListener('input',updatePrice);
$('quantity').addEventListener('change',updatePrice);
$('stockProduct').addEventListener('change',refreshDurSelects);
$('priceProduct').addEventListener('change',refreshDurSelects);

async function assignKeys(){
  if(generating)return;
  if(!genProd||!genDur)return toast('Select product and subscription first.');
  const qty=Math.max(1,Math.min(20,Number($('quantity').value)||1));
  const product=genProd,duration=genDur,btn=$('genBtn');
  generating=true;btn.disabled=true;$('genMsg').style.display='none';
  for(let s=5;s>0;s--){btn.textContent='Generating... '+s+'s';await new Promise(r=>setTimeout(r,1000))}
  const r=await api('/api/assign',{product,duration,qty});
  generating=false;btn.textContent='Generate Keys';
  if(!r.ok){toast(r.data.required!==undefined?'Insufficient balance. Required: '+money(r.data.required):(r.data.error||'Could not generate keys.'));await refresh(false);updatePrice();return}
  purchased=r.data.keys;purchasedInfo={product,duration};
  $('genMsg').style.display='block';
  $('genMsg').textContent=purchased.length+' key(s) generated. Paid '+money(r.data.total)+'. Balance: '+money(r.data.balance)+'.';
  toast(purchased.length+' key(s) generated.');
  await refresh(false);
  renderPurchased();
}
function renderPurchased(){
  const panel=$('purchasedPanel');
  if(!purchased.length){panel.classList.add('hidden');return}
  panel.classList.remove('hidden');
  const product=purchasedInfo.product,duration=purchasedInfo.duration;
  $('purchasedList').innerHTML=purchased.map((k,i)=>'<div class="keyrow"><div><div class="pn">'+safe(product)+' · '+safe(duration)+'</div><div class="mono">'+safe(k)+'</div></div><button class="btn" data-pcopy="'+i+'">Copy</button></div>').join('');
}
$('purchasedList').addEventListener('click',e=>{const i=e.target.dataset.pcopy;if(i!==undefined)copyTextValue(purchased[+i])});
function copyPurchased(){if(!purchased.length)return toast('No keys yet.');copyTextValue(purchased.join('\n'))}

/* my keys */
function toggleMyKeysMenu(force){
  const menu=$('myKeysMenu');
  const open=typeof force==='boolean'?force:!menu.classList.contains('open');
  if(open)renderMyKeysDropdown();
  menu.classList.toggle('open',open);
}
function renderMyKeysDropdown(){
  const list=$('myKeysDropdownList'),keys=(S&&S.myKeys)||[];
  if(!keys.length){list.innerHTML='<div class="mykeys-empty">You have not bought any keys yet.</div>';return}
  list.innerHTML=keys.map((x,i)=>'<div class="keyrow"><div><div class="pn">'+safe(x.product)+' · '+safe(x.duration)+'</div><div class="mono">'+safe(x.key)+'</div></div><button class="btn" data-mcopy="'+i+'">Copy</button></div>').join('');
}
$('myKeysDropdownList').addEventListener('click',e=>{const i=e.target.dataset.mcopy;if(i!==undefined)copyTextValue(S.myKeys[+i].key)});
function copyAllMyKeys(){const keys=(S&&S.myKeys)||[];if(!keys.length)return toast('No keys yet.');copyTextValue(keys.map(x=>x.key).join('\n'))}

function renderKeysPage(){
  const isAdmin=S.role==='admin';
  const rows=isAdmin?S.allKeys:S.myKeys;
  $('keysTitle').textContent=isAdmin?'All sold keys':'My Keys';
  $('myKeys').innerHTML=rows.length
    ?rows.map((x,i)=>'<tr><td>'+safe(x.product)+'</td><td>'+safe(x.duration)+'</td><td class="mono">'+safe(x.key)+'</td><td>'+safe(x.owner||'-')+'</td><td>'+safe(x.date||'')+'</td><td><button class="btn" data-kcopy="'+i+'">Copy</button></td></tr>').join('')
    :'<tr><td colspan="6" class="empty">No keys yet.</td></tr>';
  $('myKeys').dataset.src=isAdmin?'all':'mine';
}
$('myKeys').addEventListener('click',e=>{const i=e.target.dataset.kcopy;if(i===undefined)return;const rows=$('myKeys').dataset.src==='all'?S.allKeys:S.myKeys;copyTextValue(rows[+i].key)});
function copyAllKeysPage(){const rows=$('myKeys').dataset.src==='all'?S.allKeys:S.myKeys;if(!rows.length)return toast('No keys yet.');copyTextValue(rows.map(x=>x.key).join('\n'))}

/* transactions (admin) */
function filterTx(name){txFilter=name||'';renderTx();if(name)showPage('transactions')}
function renderTx(){
  if(!S||S.role!=='admin')return;
  const all=S.transactions||[];
  const rows=txFilter?all.filter(t=>t.user===txFilter):all;
  $('txTitle').textContent=txFilter?'Transactions of '+txFilter:'All transactions';
  if(txFilter){
    const added=rows.filter(t=>t.kind==='topup').reduce((a,t)=>a+t.amount,0);
    const removed=rows.filter(t=>t.kind==='deduct').reduce((a,t)=>a-t.amount,0);
    const spent=rows.filter(t=>t.kind==='purchase').reduce((a,t)=>a-t.amount,0);
    const acc=(S.resellers||[]).find(x=>x.name===txFilter);
    const bal=acc?acc.balance:(txFilter===S.name?S.balance:0);
    $('txSummary').textContent='Current balance '+money(bal)+' · Added '+money(added)+' · Removed '+money(removed)+' · Spent '+money(spent);
  }else $('txSummary').textContent=all.length+' transaction(s)';
  $('txRows').innerHTML=rows.length?rows.map(t=>{
    const what=t.kind==='purchase'?safe(t.product)+(t.qty?' × '+t.qty:''):safe(t.note||'');
    const cls=t.amount<0?'neg':'pos';
    return '<tr><td>'+safe(fmtTime(t.time))+'</td><td><span class="link" data-txuser="'+safe(t.user)+'">'+safe(t.user)+'</span></td>'+
      '<td>'+safe(TYPE_LABELS[t.kind]||t.kind)+'</td><td>'+what+'</td><td>'+safe(t.duration||'')+'</td><td>'+(t.qty||'')+'</td>'+
      '<td class="'+cls+'">'+(t.amount<0?'−':'+')+money(Math.abs(t.amount))+'</td><td>'+safe(t.by)+'</td><td>'+money(t.balance)+'</td></tr>';
  }).join(''):'<tr><td colspan="9" class="empty">No transactions.</td></tr>';
}
$('txRows').addEventListener('click',e=>{const u=e.target.dataset.txuser;if(u)filterTx(u)});
function renderMyTx(){}

/* stock (admin) */
async function addStock(){
  const keys=$('stockInput').value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
  const r=await api('/api/stock',{product:$('stockProduct').value,duration:$('stockDuration').value,keys});
  if(!r.ok)return toast(r.data.error||'Could not add keys.');
  $('stockInput').value='';toast(r.data.added+' key(s) added.');await refresh(false);
}
function renderStock(){
  $('totalStock').textContent=S.inventoryTotal+S.assignedTotal;
  $('assignedStock').textContent=S.assignedTotal;
  $('availableStock').textContent=S.inventoryTotal;
  $('stockRows').innerHTML=S.inventory.length
    ?S.inventory.map(g=>'<tr><td>'+safe(g.product)+'</td><td>'+safe(g.duration)+'</td><td>'+g.count+'</td></tr>').join('')
    :'<tr><td colspan="3" class="empty">No stock yet.</td></tr>';
}

/* accounts + balances (admin) */
async function createReseller(){
  const name=$('newResellerName').value.trim();
  const r=await api('/api/resellers',{name,pass:$('newResellerPass').value,coins:fromDisp($('newResellerCoins').value)});
  if(!r.ok)return toast(r.data.error||'Could not create login.');
  $('newResellerName').value='';$('newResellerPass').value='';$('newResellerCoins').value='0';
  toast('Login created: '+name);await refresh(false);
}
async function changeCoins(mode){
  const r=await api('/api/coins',{reseller:$('coinReseller').value,amount:fromDisp($('coinAmount').value),mode,note:$('coinNote').value});
  if(!r.ok)return toast(r.data.error||'Could not update balance.');
  $('coinAmount').value='';$('coinNote').value='';toast('Balance updated.');await refresh(false);
}
function deleteResellerByIndex(i){const x=S.resellers[i];if(x)deleteReseller(x.name)}
async function deleteReseller(name){
  if(!confirm('Delete reseller '+name+'?'))return;
  const r=await api('/api/resellers/'+encodeURIComponent(name),undefined,'DELETE');
  if(!r.ok)return toast(r.data.error||'Could not delete.');
  toast('Reseller deleted.');await refresh(false);
}
$('resellerRows').addEventListener('click',e=>{
  const u=e.target.dataset.rname;if(u)return openReseller(u);
  const i=e.target.dataset.del;if(i!==undefined)deleteResellerByIndex(+i);
});
function renderAccounts(){
  $('resellerCount').textContent=S.resellers.length;
  $('resellerCoins').textContent=money(S.resellers.reduce((a,x)=>a+(Number(x.balance)||0),0));
  $('adminStockCount').textContent=S.inventoryTotal;
  $('resellerRows').innerHTML=S.resellers.length
    ?S.resellers.map((x,i)=>'<tr><td><span class="link" data-rname="'+safe(x.name)+'">'+safe(x.name)+'</span></td><td>'+money(x.balance)+'</td><td><button class="btn danger" data-del="'+i+'">Delete</button></td></tr>').join('')
    :'<tr><td colspan="3" class="empty">No reseller logins yet.</td></tr>';
  const accounts=[S.name].concat(S.resellers.map(x=>x.name));
  const opts=accounts.map(n=>'<option value="'+safe(n)+'">'+safe(n)+(n===S.name?' (admin)':'')+'</option>').join('');
  const old=$('coinReseller').value;$('coinReseller').innerHTML=opts;if(accounts.includes(old))$('coinReseller').value=old;
  const oldP=$('priceReseller').value;
  $('priceReseller').innerHTML=S.resellers.map(x=>'<option value="'+safe(x.name)+'">'+safe(x.name)+'</option>').join('');
  if(S.resellers.some(x=>x.name===oldP))$('priceReseller').value=oldP;
  renderPriceList();
  renderResellerDetail();
}
let selectedReseller='';
function openReseller(name){selectedReseller=name;renderResellerDetail();$('resellerDetail').scrollIntoView({behavior:'smooth',block:'start'})}
function closeReseller(){selectedReseller='';renderResellerDetail()}
let detailKeys=[];
function renderResellerDetail(){
  const box=$('resellerDetail');
  const r=(S.resellers||[]).find(x=>x.name===selectedReseller);
  if(!r){box.classList.add('hidden');box.innerHTML='';return}
  detailKeys=S.allKeys.filter(k=>k.owner===r.name);
  const txs=S.transactions.filter(t=>t.user===r.name);
  const custom=Object.keys(r.prices||{});
  box.classList.remove('hidden');
  box.innerHTML='<div class="mykeys-head"><h2 style="margin:0">Account: '+safe(r.name)+'</h2><button class="btn" data-rclose="1">Close</button></div>'+
    '<div class="stats" style="margin-top:12px">'+
    '<div class="stat"><small>Username</small><strong style="font-size:15px">'+safe(r.name)+'</strong></div>'+
    '<div class="stat"><small>Password</small><strong class="mono" style="font-size:15px">'+safe(r.password||'—')+'</strong></div>'+
    '<div class="stat"><small>Wallet</small><strong>'+money(r.balance)+'</strong></div>'+
    '<div class="stat"><small>Keys bought</small><strong>'+detailKeys.length+'</strong></div></div>'+
    '<h2>Keys bought</h2><div class="tablewrap"><table><thead><tr><th>Product</th><th>Duration</th><th>Key</th><th>Date</th><th></th></tr></thead><tbody>'+
    (detailKeys.length?detailKeys.map((k,i)=>'<tr><td>'+safe(k.product)+'</td><td>'+safe(k.duration)+'</td><td class="mono">'+safe(k.key)+'</td><td>'+safe(k.date||'')+'</td><td><button class="btn" data-rkey="'+i+'">Copy</button></td></tr>').join(''):'<tr><td colspan="5" class="empty">No keys bought yet.</td></tr>')+
    '</tbody></table></div>'+
    '<h2 style="margin-top:14px">Transactions</h2><div class="tablewrap"><table><thead><tr><th>Time</th><th>Type</th><th>Product</th><th>Duration</th><th>Qty</th><th>Amount</th><th>By</th><th>Balance</th></tr></thead><tbody>'+
    (txs.length?txs.map(t=>'<tr><td>'+safe(fmtTime(t.time))+'</td><td>'+safe(TYPE_LABELS[t.kind]||t.kind)+'</td><td>'+safe(t.product||(t.note||''))+'</td><td>'+safe(t.duration||'')+'</td><td>'+(t.qty||'')+'</td><td class="'+(t.amount<0?'neg':'pos')+'">'+(t.amount<0?'−':'+')+money(Math.abs(t.amount))+'</td><td>'+safe(t.by)+'</td><td>'+money(t.balance)+'</td></tr>').join(''):'<tr><td colspan="8" class="empty">No transactions yet.</td></tr>')+
    '</tbody></table></div>'+
    '<h2 style="margin-top:14px">Custom prices</h2><div class="notice">'+(custom.length?custom.map(k=>{const [p,d]=k.split('|');return safe(p)+' · '+safe(d)+': '+money(r.prices[k])}).join('<br>'):'None. Product prices apply.')+'</div>';
}
$('resellerDetail').addEventListener('click',e=>{
  if(e.target.dataset.rclose){return closeReseller()}
  const i=e.target.dataset.rkey;if(i!==undefined)copyTextValue(detailKeys[+i].key);
});
function renderPriceList(){
  const r=(S.resellers||[]).find(x=>x.name===$('priceReseller').value),el=$('priceList');
  if(!r){el.textContent='Select a reseller to see their prices.';return}
  el.innerHTML='<b>'+safe(r.name)+'</b><br>'+S.products.map(p=>{
    const subs=subsFor(p,r.prices);
    return '<div style="margin-top:8px"><b>'+safe(p)+'</b><br>'+(subs.length?subs.map(d=>safe(d)+': '+fmtPrice(priceFor(r.prices,p,d))+(r.prices[p+'|'+d]!==undefined?' (custom)':'')).join(' · '):'No subscriptions')+'</div>';
  }).join('');
}
$('priceReseller').addEventListener('change',renderPriceList);
async function saveIndividualPrice(){
  const reseller=$('priceReseller').value;
  if($('priceAmount').value==='')return toast('Enter a price.');
  const amount=fromDisp($('priceAmount').value);
  const r=await api('/api/prices',{reseller,product:$('priceProduct').value,duration:$('priceDurationAdmin').value,amount});
  if(!r.ok)return toast(r.data.error||'Could not save price.');
  toast('Price saved for '+reseller);await refresh(false);
}
async function saveAccount(){
  const r=await api('/api/account',{currentPass:$('accCur').value,newName:$('accName').value.trim(),newPass:$('accNew').value});
  if(!r.ok)return $('accMsg').textContent=r.data.error||'Could not save.';
  current.name=r.data.name;$('accCur').value='';$('accNew').value='';
  $('accMsg').textContent='Saved.';toast('Account updated.');await refresh(false);
}

/* catalog (admin): products and their own subscriptions + prices */
function renderCatalog(){
  $('prodAdminRows').innerHTML=S.products.map(p=>'<tr><td><input value="'+safe(p)+'" data-pren="'+safe(p)+'"></td><td><button class="btn danger" data-pdel="'+safe(p)+'">Delete</button></td></tr>').join('')||'<tr><td colspan="2" class="empty">No products yet.</td></tr>';
  const el=$('ppProduct'),v=el.value;
  el.innerHTML=S.products.map(x=>'<option value="'+safe(x)+'">'+safe(x)+'</option>').join('');
  if(S.products.includes(v))el.value=v;
  renderProductSubs();
}
function renderProductSubs(){
  const p=$('ppProduct').value;
  const rows=(S.productPrices||[]).filter(x=>x.product===p).sort((a,b)=>S.durations.indexOf(a.duration)-S.durations.indexOf(b.duration));
  $('ppRows').innerHTML=rows.length
    ?rows.map(x=>'<tr><td>'+safe(x.duration)+'</td><td><input type="number" min="0" step="0.01" value="'+dispNum(x.price)+'" data-ppedit="'+safe(x.duration)+'" style="width:110px"></td><td><button class="btn danger" data-ppdel="'+safe(x.duration)+'">Delete</button></td></tr>').join('')
    :'<tr><td colspan="3" class="empty">No subscriptions for this product yet. Add one above.</td></tr>';
}
$('ppProduct').addEventListener('change',renderProductSubs);
async function addProductSub(){
  const product=$('ppProduct').value;
  if(!product)return toast('Add a product first.');
  if($('ppPrice').value==='')return toast('Enter a price.');
  const price=fromDisp($('ppPrice').value);
  const r=await api('/api/product-subs',{product,amount:$('newDurAmt').value,unit:$('newDurUnit').value,price});
  if(!r.ok)return toast(r.data.error||'Could not add subscription.');
  $('ppPrice').value='';toast('Subscription added to '+product+'.');await refresh(false);
}
$('ppRows').addEventListener('change',async e=>{
  const dur=e.target.dataset.ppedit;if(!dur)return;
  if(e.target.value===''){toast('Enter a price.');return refresh(false)}
  const r=await api('/api/product-prices',{product:$('ppProduct').value,duration:dur,price:fromDisp(e.target.value)});
  toast(r.ok?'Price saved.':(r.data.error||'Could not save price.'));await refresh(false);
});
$('ppRows').addEventListener('click',async e=>{
  const dur=e.target.dataset.ppdel;if(!dur)return;
  if(!confirm('Delete "'+dur+'" from this product?'))return;
  const r=await api('/api/product-prices',{product:$('ppProduct').value,duration:dur},'DELETE');
  toast(r.ok?'Subscription removed.':(r.data.error||'Could not remove.'));await refresh(false);
});
async function addProduct(){
  const r=await api('/api/products',{name:$('newProdName').value.trim()});
  if(!r.ok)return toast(r.data.error||'Could not add product.');
  $('newProdName').value='';toast('Product added.');await refresh(false);
}
$('prodAdminRows').addEventListener('change',async e=>{
  const old=e.target.dataset.pren;if(!old)return;
  const r=await api('/api/products/'+encodeURIComponent(old),{name:e.target.value.trim()},'PUT');
  if(!r.ok)toast(r.data.error||'Could not rename.');else toast('Product renamed.');
  await refresh(false);
});
$('prodAdminRows').addEventListener('click',async e=>{
  const name=e.target.dataset.pdel;if(!name)return;
  if(!confirm('Delete product "'+name+'"? Its keys in stock will be removed.'))return;
  const r=await api('/api/products/'+encodeURIComponent(name),undefined,'DELETE');
  if(!r.ok)return toast(r.data.error||'Could not delete.');
  toast('Product deleted.');await refresh(false);
});
/* maintenance */
function renderMaint(){
  const on=!!S.maintenance,isAdmin=S.role==='admin';
  $('maintScreen').classList.toggle('show',on&&!isAdmin);
  $('maintSwitch').classList.toggle('on',on);
  $('maintState').textContent=on?'ON':'OFF';
  if(on&&!isAdmin)toggleMyKeysMenu(false);
}
async function toggleMaintenance(){
  const r=await api('/api/maintenance',{on:!S.maintenance});
  if(!r.ok)return toast(r.data.error||'Could not change maintenance.');
  toast('Maintenance '+(r.data.maintenance?'ON':'OFF'));await refresh(false);
}
setInterval(async()=>{
  if(!token||!current||!S||document.hidden||userBusy())return;
  try{
    if(current.role!=='admin'){
      const r=await fetch('/api/status');const d=await r.json();
      if(!!d.maintenance!==!!S.maintenance){await refresh(true);return}
    }
    const page=document.querySelector('.page.active');
    if(page&&(page.id==='support'||page.id==='topup'))await refresh(true);
  }catch(e){}
},10000);

/* render everything for current data */
function render(){
  if(!S||!current)return;
  renderMaint();
  fillSelects();
  const isAdmin=S.role==='admin';
  $('balance').textContent=money(S.balance);
  $('drawerBalance').textContent=money(S.balance);
  $('panelTitle').textContent=isAdmin?'Admin Panel':'Seller Panel';
  $('drawerName').textContent=S.name||'';
  $('drawerAvatar').textContent=(S.name||'?').replace(/^[^A-Za-z0-9]+/,'').charAt(0).toUpperCase()||'?';
  $('drawerRole').textContent=isAdmin?'ADMIN':(S.sub?'LIKE SUBSELLER':(S.role==='customer'?'CUSTOMER':'RESELLER'));
  document.querySelectorAll('#settingsMenu [data-res]').forEach(el=>{el.textContent=isAdmin?el.dataset.adm:el.dataset.res});
  $('myKeysSettingsBtn').style.display='';
  document.querySelectorAll('.admin-only').forEach(x=>x.style.display=isAdmin?'':'none');
  $('priceAmount').placeholder='Price';
  renderKeysPage();
  renderMyKeysDropdown();
  updatePrice();
  renderPurchased();
  document.querySelectorAll('.reseller-only').forEach(x=>x.style.display=isAdmin?'none':'');
  if(S.sub)document.querySelectorAll('[data-page="subres"]').forEach(x=>x.style.display='none');
  if(isAdmin||S.role==='financial'){renderStock();renderAccounts();renderCatalog();renderTx();renderAdminPortal();renderDiscord()}
  renderTopups();renderSupport();renderDownloads();applyRoleUI();renderVps();notifyNew();
}

/* wallet top-ups: see the wallet section below */
$('topupAdminRows').addEventListener('click',async e=>{
  const id=e.target.dataset.proof;if(id){openTopupProof(id);return}
  const approve=e.target.dataset.approve;if(approve){if(!confirm('Approve this payment and credit the reseller wallet?'))return;const r=await api('/api/admin/topups/'+encodeURIComponent(approve)+'/approve',{});if(!r.ok)return toast(r.data.error||'Could not approve.');toast('Payment approved and wallet credited.');await refresh(false);return}
  const reject=e.target.dataset.reject;if(reject){const note=prompt('Reason for rejection (optional):')||'';const r=await api('/api/admin/topups/'+encodeURIComponent(reject)+'/reject',{note});if(!r.ok)return toast(r.data.error||'Could not reject.');toast('Request rejected.');await refresh(false)}
});
async function openTopupProof(id){
  let r;try{r=await fetch('/api/admin/topups/'+encodeURIComponent(id)+'/proof',{headers:{'X-Token':token}})}catch(e){return toast('Could not open proof.')}
  if(!r.ok)return toast('Could not open proof.');
  const blob=await r.blob(),url=URL.createObjectURL(blob),w=window.open('','_blank');
  if(!w){URL.revokeObjectURL(url);return toast('Allow pop-ups to view proof.')}
  w.document.write('<title>Payment proof</title><meta name="viewport" content="width=device-width,initial-scale=1"><body style="margin:0;background:#10091d;display:grid;place-items:center;min-height:100vh"><img style="max-width:96vw;max-height:96vh;object-fit:contain" src="'+url+'"></body>');
  w.addEventListener('beforeunload',()=>URL.revokeObjectURL(url));
}

/* admin account and portal settings */
async function createAdmin(){
  const name=$('newAdminName').value.trim(),pass=$('newAdminPass').value;
  const r=await api('/api/admins',{name,pass,role:$('newAdminRole').value});
  if(!r.ok){$('adminCreateMsg').textContent=r.data.error||'Could not create admin.';return}
  $('newAdminName').value='';$('newAdminPass').value='';$('adminCreateMsg').textContent='Admin login created.';toast('Admin login created.');await refresh(false);
}
async function savePortalSettings(){
  const r=await api('/api/admin/settings',{paymentInstructions:$('adminPaymentInstructions').value,supportEmail:$('adminSupportEmail').value.trim()});
  if(!r.ok){$('portalSettingsMsg').textContent=r.data.error||'Could not save settings.';return}
  $('portalSettingsMsg').textContent='Saved.';toast('Portal settings saved.');await refresh(false);
}
function renderAdminPortal(){
  if(!S||S.role!=='admin')return;
  $('roleUser').innerHTML=(S.roleUsers||[]).map(x=>'<option value="'+safe(x.name)+'">'+safe(x.name)+' ('+safe(x.role)+')</option>').join('')||'<option value="">No customer or reseller accounts</option>';
  $('adminPaymentInstructions').value=(S.settings&&S.settings.paymentInstructions)||'';
  $('adminSupportEmail').value=(S.settings&&S.settings.supportEmail)||'';
  const admins=S.admins||[];
  $('adminUsersRows').innerHTML=admins.length?admins.map(x=>'<div class="download-item"><div><b>'+safe(x.name)+'</b><div class="muted">'+(x.role==='financial'?'Financial admin':'Administrator')+'</div></div></div>').join(''):'<div class="empty">No admin accounts.</div>';
}

/* support tickets */
async function createTicket(){
  const subject=$('ticketSubject').value.trim(),message=$('ticketMessage').value.trim();
  if(!subject||!message)return toast('Enter a subject and message.');
  const r=await api('/api/support',{subject,category:$('ticketCategory').value,message});
  if(!r.ok)return toast(r.data.error||'Could not send message.');
  $('ticketSubject').value='';$('ticketMessage').value='';toast('Message sent to admin.');await refresh(false);
}
async function replyTicket(id){
  const input=$('reply-'+id),message=input?input.value.trim():'';if(!message)return toast('Type a reply first.');
  const r=await api('/api/support/'+encodeURIComponent(id)+'/reply',{message});
  if(!r.ok)return toast(r.data.error||'Could not send reply.');
  toast('Reply sent.');await refresh(false);
}
function renderSupport(){
  if(!S)return;
  const email=(S.settings&&S.settings.supportEmail)||'';
  $('supportContact').innerHTML=email?'Support email: <a href="mailto:'+safe(email)+'">'+safe(email)+'</a>':'Use the message form below to contact admin.';
  const tickets=S.supportTickets||[];
  $('supportListTitle').textContent=S.role==='admin'?'Support inbox':'My support requests';
  $('supportTicketRows').innerHTML=tickets.length?tickets.map(t=>'<div class="ticket"><div class="mykeys-head"><div><b>'+safe(t.subject)+'</b><div class="muted">'+safe(t.user)+' · '+safe(t.category)+' · '+safe(t.status.toUpperCase())+' · '+safe(t.updated)+'</div></div></div>'+(t.messages||[]).map(m=>'<div class="ticket-message"><small>'+safe(m.sender)+' · '+safe(m.created)+(m.role==='admin'?' · ADMIN':'')+'</small><div>'+safe(m.message).replace(/\n/g,'<br>')+'</div></div>').join('')+'<div class="field" style="margin-top:9px"><textarea id="reply-'+safe(t.id)+'" rows="2" placeholder="Write a reply"></textarea></div><button class="btn primary" data-ticket-reply="'+safe(t.id)+'">Send reply</button></div>').join(''):'<div class="empty">No support messages yet.</div>';
}
$('supportTicketRows').addEventListener('click',e=>{const id=e.target.dataset.ticketReply;if(id)replyTicket(id)});

/* downloads */
async function addDownload(){
  const title=$('downloadTitle').value.trim(),url=$('downloadUrl').value.trim(),file=$('downloadFile').files[0];
  if(!$('downloadProduct').value.trim())return toast('Enter the product name.');
  if(!title)return toast('Enter a download title.');
  if(!url&&!file)return toast('Add a link or choose a file.');
  if(file&&file.size>8*1024*1024)return toast('File must be 8 MB or smaller.');
  const fd=new FormData();fd.append('title',title);fd.append('product',$('downloadProduct').value.trim());fd.append('url',url);if(file)fd.append('file',file);
  const r=await apiForm('/api/admin/downloads',fd);
  if(!r.ok)return toast(r.data.error||'Could not save download.');
  $('downloadTitle').value='';$('downloadProduct').value='';$('downloadUrl').value='';$('downloadFile').value='';toast('Download saved.');await refresh(false);
}
function renderDownloads(){
  if(!S)return;
  const items=S.downloads||[],U=S.unlock||{level:0,total:0,step:10},isAdm=S.role==='admin';
  const top=isAdm
    ?'<div class="field"><label>Top-up amount needed per unlock</label><div class="mykeys-actions"><input id="topupStepInput" type="number" min="0.01" step="0.01" value="'+dispNum(U.step)+'"><button class="btn" type="button" onclick="saveTopupStep()">Save</button></div></div>'
    :'<div class="notice">Unlocked links: '+U.level+' · Approved top-ups: '+money(U.total)+' · Every '+money(U.step)+' of approved top-up unlocks one more link.</div>';
  $('downloadRows').innerHTML=top+(items.length?items.map(x=>{
    const needed=Math.max(0,(x.tier||0)*U.step-U.total);
    const locked=!isAdm&&x.locked;
    return '<div class="download-item"><div><b>'+safe(x.title)+'</b><div class="muted">'+safe(x.product||'General')+' · '+safe(x.created)+(x.file_name?' · '+safe(x.file_name):'')+(x.tier?' · unlock tier '+x.tier:'')+'</div>'
      +(locked?'<div class="muted">'+(needed>0?'Locked — top up '+money(needed)+' more to unlock':'Locked on your account')+'</div>':'')
      +'</div><div class="mykeys-actions">'
      +(!locked&&x.url?'<a class="btn" href="'+safe(x.url)+'" target="_blank" rel="noopener noreferrer">Open link</a>':'')
      +(!locked&&x.has_file?'<button class="btn primary" data-download="'+safe(x.id)+'">Download file</button>':'')
      +(isAdm?'<input type="number" min="0" step="1" value="'+(x.tier||0)+'" id="tier-'+safe(x.id)+'" style="width:70px"><button class="btn" type="button" data-download-tier="'+safe(x.id)+'">Set tier</button><button class="btn danger" data-download-delete="'+safe(x.id)+'">Delete</button>':'')
      +'</div></div>';
  }).join(''):'<div class="empty">No downloads yet.</div>');
}
$('downloadRows').addEventListener('click',e=>{const id=e.target.dataset.downloadTier;if(id)saveDownloadTier(id)});
async function saveDownloadTier(id){
  const r=await api('/api/admin/downloads/'+encodeURIComponent(id)+'/tier',{tier:Number($('tier-'+id).value||0)});
  toast(r.ok?'Tier saved.':(r.data.error||'Could not save tier.'));
  if(r.ok)await refresh(false);
}
async function saveTopupStep(){
  const r=await api('/api/admin/topup-step',{step:fromDisp($('topupStepInput').value)});
  toast(r.ok?'Top-up amount saved.':(r.data.error||'Could not save.'));
  if(r.ok)await refresh(false);
}
$('downloadRows').addEventListener('click',async e=>{
  const id=e.target.dataset.download;if(id){let r;try{r=await fetch('/api/downloads/'+encodeURIComponent(id)+'/file',{headers:{'X-Token':token}})}catch(err){return toast('Download failed.')};if(!r.ok)return toast('Download failed.');const blob=await r.blob(),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='download';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);return}
  const del=e.target.dataset.downloadDelete;if(del){if(!confirm('Delete this download?'))return;const r=await api('/api/admin/downloads/'+encodeURIComponent(del),undefined,'DELETE');if(!r.ok)return toast(r.data.error||'Could not delete.');toast('Download deleted.');await refresh(false)}
});

/* page-load: restore a session within the last 2 hours */
(async function start(){
  const s=loadSession();
  if(!s){showLogin();return}
  token=s.token;current={role:s.role,name:s.name};
  armExpiry(s.expires);
  if(await refresh(true)){enterApp(false)}else{clearSession();showLogin()}
})();

/* reseller account: change own password */
async function saveMyPassword(){
  const r=await api('/api/password',{currentPass:$('myCurPass').value,newPass:$('myNewPass').value});
  if(!r.ok)return $('myPassMsg').textContent=r.data.error||'Could not change password.';
  $('myCurPass').value='';$('myNewPass').value='';$('myPassMsg').textContent='Password changed.';toast('Password changed.');
}

/* backup + restore (admin) */
async function downloadBackup(){
  const r=await fetch('/api/admin/backup?gz=1',{headers:{'X-Token':token}});
  if(!r.ok)return toast('Could not create backup.');
  const blob=await r.blob();
  const cd=r.headers.get('Content-Disposition')||'';
  const m=cd.match(/filename="([^"]+)"/);
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=m?m[1]:'ShadowX-backup.json';
  document.body.appendChild(a);a.click();a.remove();
  toast('Backup downloaded.');
}
async function restoreBackup(){
  const f=$('restoreFile').files[0];
  if(!f)return $('restoreMsg').textContent='Choose a backup file first.';
  let data;
  if(f.size>200*1024*1024)return $('restoreMsg').textContent='This backup is over 200 MB.';
  if(!confirm('Restore this backup? Accounts, prices, stock and transactions in the file will be added or updated.'))return;
  let resp;
  try{resp=await fetch('/api/admin/restore',{method:'POST',headers:{'Content-Type':'application/octet-stream','X-Token':token},body:f})}catch(e){return $('restoreMsg').textContent='Network error. Try again.'}
  let jd={},raw='';try{raw=await resp.text();jd=JSON.parse(raw)}catch(e){}
  const r={ok:resp.ok,data:jd};
  if(resp.status===401)return $('restoreMsg').textContent='Your login has expired. Log in again, then restore.';
  if(!r.ok)return $('restoreMsg').textContent=(r.data.error||('Restore failed (server status '+resp.status+'). '+raw.slice(0,160)));
  const c=r.data.counts||{};
  $('restoreMsg').textContent='Restored: '+Object.keys(c).map(k=>k+' '+c[k]).join(', ')+'.';
  $('restoreFile').value='';toast('Backup restored.');await refresh(false);
}


/* ===== currency (LKR default, switch to USD any time; data stays stored in USD) ===== */
function setCurrency(c){CUR=c==='USD'?'USD':'LKR';try{localStorage.setItem('ffg_cur',CUR)}catch(e){}applyCur()}
function applyCur(){
  document.querySelectorAll('[data-curlabel]').forEach(el=>{el.textContent=el.dataset.curlabel.replace('%c',CUR==='LKR'?'Rs':'$')});
  document.querySelectorAll('.cur-seg button').forEach(b=>b.classList.toggle('on',b.dataset.cur===CUR));
  const hint=CUR==='LKR'?'Prices are entered in LKR (Rs).':'Prices are entered in USD ($). Rate: $1 = Rs '+RATE+'.';
  ['ppPricePreview','priceAmountPreview'].forEach(id=>{const e=$(id);if(e)e.textContent=hint});
  $('balance').textContent=money(S?S.balance:0);$('drawerBalance').textContent=money(S?S.balance:0);
  if(S){try{render()}catch(err){console.error('render',err)}}
}
document.querySelectorAll('.cur-seg button').forEach(b=>b.addEventListener('click',()=>setCurrency(b.dataset.cur)));

/* ===== wallet page ===== */
let tuFilter='pending';
function copyPayInfo(){const t=$('paymentInstructions').textContent.trim();if(!t)return toast('Nothing to copy.');copyTextValue(t)}
function resetDrop(){$('dropZone').classList.remove('has');$('dropPreview').removeAttribute('src');$('dropName').textContent='';$('topupProof').value=''}
$('topupProof').addEventListener('change',()=>{
  const f=$('topupProof').files[0];
  if(!f){resetDrop();return}
  $('dropName').textContent=f.name;
  if(f.type.startsWith('image/')){$('dropPreview').src=URL.createObjectURL(f);$('dropZone').classList.add('has')}
});
$('quickAmts').addEventListener('click',e=>{const q=e.target.dataset.q;if(q){$('topupAmount').value=q;$('topupAmount').focus()}});
$('methodChips').addEventListener('click',e=>{const m=e.target.dataset.m;if(!m)return;$('topupMethod').value=m;document.querySelectorAll('#methodChips .chip').forEach(c=>c.classList.toggle('on',c.dataset.m===m))});
$('topupFilter').addEventListener('click',e=>{const f=e.target.dataset.f;if(!f)return;tuFilter=f;document.querySelectorAll('#topupFilter .chip').forEach(c=>c.classList.toggle('on',c.dataset.f===f));renderTopups()});
async function submitTopup(){
  const file=$('topupProof').files[0];
  const shown=Number($('topupAmount').value||0);
  if(!(shown>0))return toast('Enter a valid amount.');
  if(!file)return toast('Attach the payment screenshot.');
  if(!file.type.startsWith('image/'))return toast('The proof must be an image.');
  if(file.size>5*1024*1024)return toast('Screenshot must be 5 MB or smaller.');
  const fd=new FormData();fd.append('amount',String(fromDisp(shown)));fd.append('method',$('topupMethod').value);
  fd.append('reference',$('topupReference').value);fd.append('proof',file);
  const r=await apiForm('/api/topups',fd);
  if(!r.ok)return toast(r.data.error||'Could not send request.');
  $('topupAmount').value='';$('topupReference').value='';resetDrop();
  toast('Top-up request sent to admin.');await refresh(false);
}
const badge=s=>'<span class="badge '+safe(s)+'">'+safe(s)+'</span>';
function renderTopups(){
  if(!S)return;
  $('paymentInstructions').textContent=(S.settings&&S.settings.paymentInstructions)||'Admin has not added payment instructions yet.';
  $('walletCurBadge').textContent=CUR;
  const qa=CUR==='LKR'?[500,1000,2000,5000]:[5,10,20,50];
  $('quickAmts').innerHTML=qa.map(v=>'<button type="button" class="chip" data-q="'+v+'">'+(CUR==='LKR'?'Rs ':'$')+v.toLocaleString('en-US')+'</button>').join('');
  const mine=(S.topups||[]).filter(x=>x.user===S.name);
  const sum=st=>mine.filter(x=>x.status===st).reduce((a,x)=>a+Number(x.amount||0),0);
  $('walletAmt').textContent=money(S.balance);
  $('walletPending').textContent=money(sum('pending'));
  $('walletApproved').textContent=money(sum('approved'));
  $('walletKeys').textContent=(S.myKeys||[]).length;
  $('myTopupRows').innerHTML=mine.length?mine.map(x=>'<div class="tcard st-'+safe(x.status)+'"><div class="tc-top"><div class="tc-main"><b>'+safe(money(x.amount))+'</b><span class="muted">'+safe(x.method)+' · '+safe(x.created)+'</span></div>'+badge(x.status)+'</div>'+
    (x.reference?'<div class="tc-meta">Ref: '+safe(x.reference)+'</div>':'')+(x.admin_note&&x.status!=='pending'?'<div class="tc-meta">'+safe(x.admin_note)+'</div>':'')+'</div>').join(''):'<div class="empty">No top-up requests yet.</div>';
  if(S.role==='admin'){
    const all=S.topups||[],pend=all.filter(x=>x.status==='pending');
    const dot=$('topupPendingDot');dot.textContent=pend.length;dot.style.display=pend.length?'inline-grid':'none';
    const list=tuFilter==='pending'?pend:all;
    $('topupAdminRows').innerHTML=list.length?list.map(x=>'<div class="tcard st-'+safe(x.status)+'"><div class="tc-top"><div class="tc-av">'+safe((x.user||'?').charAt(0).toUpperCase())+'</div><div class="tc-main"><b>'+safe(x.user)+'</b><span class="muted">'+safe(x.method)+' · '+safe(x.created)+'</span></div><div class="tc-amt">'+safe(money(x.amount))+'</div></div>'+
      '<div class="tc-meta">'+badge(x.status)+(x.reference?' &nbsp;Ref: '+safe(x.reference):'')+(x.admin_note?' &nbsp;· '+safe(x.admin_note):'')+'</div>'+
      '<div class="tc-actions"><button class="btn" data-proof="'+safe(x.id)+'">View proof</button>'+(x.status==='pending'?'<button class="btn primary" data-approve="'+safe(x.id)+'">Approve</button><button class="btn danger" data-reject="'+safe(x.id)+'">Reject</button>':'')+'</div></div>').join(''):'<div class="empty">'+(tuFilter==='pending'?'No pending requests.':'No top-up requests.')+'</div>';
  }
}

/* ===== analytics (admin) ===== */
let anDays=30,anMetric='revenue',anData=null;
const AN_ICON={purchase:'🛒',topup:'➕',deduct:'➖',login:'🟢',online:'🟢',logout:'⚪',failed_login:'🔴'};
function shortT(t){try{return new Date(String(t).replace(' ','T')).toLocaleString('en-GB',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'})}catch(e){return t||''}}
async function loadAnalytics(days){
  if(days)anDays=days;
  document.querySelectorAll('#anRange .chip').forEach(b=>b.classList.toggle('on',+b.dataset.days===anDays));
  $('anBody').classList.add('loading');
  const r=await api('/api/admin/analytics?days='+anDays);
  $('anBody').classList.remove('loading');
  if(!r.ok)return toast(r.data.error||'Could not load analytics.');
  anData=r.data;renderAnalytics();
}
$('anRange').addEventListener('click',e=>{const d=e.target.dataset.days;if(d)loadAnalytics(+d)});
function barsSvg(vals,labels,chart){
  const W=340,base=128,top=14,H=150,n=vals.length,gap=n>45?1:(n>14?2:5);
  let bw=(W-gap*(n-1))/n;bw=Math.min(bw,n<=7?40:bw);
  const total=n*bw+gap*(n-1),x0=(W-total)/2,max=Math.max.apply(null,vals.concat([0.000001]));
  let g='<defs><linearGradient id="barg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#b79cff"/><stop offset="1" stop-color="#6d28d9"/></linearGradient></defs>';
  [0.5,1].forEach(f=>{const y=base-f*(base-top);g+='<line x1="0" x2="'+W+'" y1="'+y+'" y2="'+y+'"/>'});
  vals.forEach((v,i)=>{const h=v>0?Math.max(3,v/max*(base-top)):1;g+='<rect class="bar" data-chart="'+chart+'" data-i="'+i+'" x="'+(x0+i*(bw+gap)).toFixed(2)+'" y="'+(base-h).toFixed(2)+'" width="'+bw.toFixed(2)+'" height="'+h.toFixed(2)+'" rx="'+Math.min(3,bw/2).toFixed(1)+'"/>'});
  labels.forEach(([i,t])=>{const x=x0+i*(bw+gap)+bw/2;g+='<text x="'+x.toFixed(1)+'" y="'+(H-4)+'" text-anchor="'+(i===0?'start':(i===n-1?'end':'middle'))+'">'+safe(t)+'</text>'});
  return '<svg class="chart" viewBox="0 0 '+W+' '+H+'">'+g+'</svg>';
}
function hbars(items,val,label,sub){
  const max=Math.max.apply(null,items.map(val).concat([0.000001]));
  return items.length?items.map(x=>'<div class="hbar"><div class="hbar-top"><span>'+safe(label(x))+'</span><span>'+sub(x)+'</span></div><div class="hbar-track"><div class="hbar-fill" style="width:'+Math.max(3,val(x)/max*100).toFixed(1)+'%"></div></div></div>').join(''):'<div class="empty">No data in this period.</div>';
}
function anMetricVal(s){return anMetric==='keys'?s.keys:(anMetric==='topups'?s.topups:s.revenue)}
function anFmt(v){return anMetric==='keys'?v+' key'+(v===1?'':'s'):money(v)}
function renderAnalytics(){
  const d=anData;if(!d)return;const t=d.totals,sr=d.series;
  const dl=x=>{const dt=new Date(x+'T00:00:00');return dt.toLocaleDateString('en-GB',{day:'numeric',month:'short'})};
  const n=sr.length,lab=n===1?[[0,dl(sr[0].date)]]:[[0,dl(sr[0].date)],[Math.floor((n-1)/2),dl(sr[Math.floor((n-1)/2)].date)],[n-1,dl(sr[n-1].date)]];
  const vals=sr.map(anMetricVal),sum=vals.reduce((a,b)=>a+b,0);
  const hrs=d.hours,hLab=[[0,'12am'],[6,'6am'],[12,'12pm'],[18,'6pm'],[23,'11pm']];
  const per=d.days===1?'today':'in the last '+d.days+' days';
  const feed=d.feed.map(f=>{
    const k=f.kind,amt=f.amount;
    let txt;if(k==='purchase')txt='bought '+safe(f.text);else if(k==='topup')txt='wallet +'+safe(money(Math.abs(amt)))+(f.text?' · '+safe(f.text):'');else if(k==='deduct')txt='wallet −'+safe(money(Math.abs(amt)))+(f.text?' · '+safe(f.text):'');
    else if(k==='login')txt='signed in';else if(k==='online')txt='came back online';else if(k==='logout')txt='signed out';else if(k==='failed_login')txt='failed login attempt';else txt=safe(f.text||k);
    const right=(k==='purchase'||k==='topup'||k==='deduct')?'<div class="feed-amt '+(amt<0?'neg':'pos')+'">'+(amt<0?'−':'+')+safe(money(Math.abs(amt)))+'</div>':'';
    return '<div class="feed-item"><div class="feed-ic">'+(AN_ICON[k]||'•')+'</div><div class="feed-main"><b>'+safe(f.user)+'</b> '+txt+'<small>'+safe(shortT(f.time))+'</small></div>'+right+'</div>';
  }).join('')||'<div class="empty">No activity yet.</div>';
  $('anBody').innerHTML=
   '<div class="an-grid">'+
   '<div class="an-card good"><small>Revenue</small><b>'+safe(money(t.revenue))+'</b><span>'+t.orders+' order'+(t.orders===1?'':'s')+'</span></div>'+
   '<div class="an-card"><small>Keys sold</small><b>'+t.keys+'</b><span>'+t.keysSoldAllTime+' all time</span></div>'+
   '<div class="an-card"><small>Wallet top-ups</small><b>'+safe(money(t.topupApproved+t.topupManual))+'</b><span>approved '+safe(money(t.topupApproved))+' · manual '+safe(money(t.topupManual))+'</span></div>'+
   '<div class="an-card"><small>Logins</small><b>'+t.logins+'</b><span>'+t.activeUsers+' different user'+(t.activeUsers===1?'':'s')+'</span></div>'+
   '<div class="an-card '+(t.pendingCount?'warn':'')+'"><small>Pending top-ups</small><b>'+t.pendingCount+'</b><span>'+safe(money(t.pendingAmount))+' waiting</span></div>'+
   '<div class="an-card"><small>Reseller wallets</small><b>'+safe(money(t.walletTotal))+'</b><span>'+t.resellers+' reseller'+(t.resellers===1?'':'s')+'</span></div>'+
   '<div class="an-card"><small>Keys in stock</small><b>'+t.stockLeft+'</b><span>'+d.lowStock.length+' running low</span></div>'+
   '<div class="an-card good"><small>Online now</small><b>'+d.online.length+'</b><span>seen in last 3 min</span></div>'+
   '</div>'+
   '<div class="panel"><div class="sec-head"><h2>Sales trend</h2><div class="range" id="anMetric"><button type="button" class="chip'+(anMetric==='revenue'?' on':'')+'" data-m="revenue">Revenue</button><button type="button" class="chip'+(anMetric==='keys'?' on':'')+'" data-m="keys">Keys</button><button type="button" class="chip'+(anMetric==='topups'?' on':'')+'" data-m="topups">Top-ups</button></div></div>'+
   '<div class="chart-cap" id="anCap">Total <b>'+safe(anFmt(anMetric==='keys'?sum:sum))+'</b> '+per+'. Tap a bar for the day.</div>'+barsSvg(vals,lab,'daily')+'</div>'+
   '<div class="panel"><h2>Top products</h2>'+hbars(d.products,x=>x.revenue,x=>x.name,x=>safe(money(x.revenue))+' · '+x.keys+' key'+(x.keys===1?'':'s'))+'</div>'+
   '<div class="panel"><h2>Top resellers</h2>'+hbars(d.resellers,x=>x.revenue,x=>x.name,x=>safe(money(x.revenue))+' · '+x.orders+' order'+(x.orders===1?'':'s'))+'</div>'+
   '<div class="panel"><h2>Busy hours (Sri Lanka time)</h2><div class="chart-cap" id="anCapH">Tap a bar to see orders in that hour.</div>'+barsSvg(hrs,hLab,'hours')+'</div>'+
   '<div class="panel"><h2>Top-up methods</h2>'+hbars(d.methods,x=>x.amount,x=>x.name,x=>safe(money(x.amount))+' · '+x.count+'×')+'</div>'+
   '<div class="panel"><h2>Online now</h2>'+(d.online.length?d.online.map(n=>'<span class="online-chip">'+safe(n)+'</span>').join(''):'<div class="empty">Nobody is online right now.</div>')+'</div>'+
   (d.lowStock.length?'<div class="panel"><h2>Low stock</h2>'+d.lowStock.map(x=>'<div class="hbar-top" style="margin:8px 0"><span>'+safe(x.product)+' · '+safe(x.duration)+'</span><span class="'+(x.count===0?'neg':'')+'">'+x.count+' left</span></div>').join('')+'</div>':'')+
   '<div class="panel"><h2>Recent activity</h2>'+feed+'</div>';
}
$('anBody').addEventListener('click',e=>{
  const m=e.target.dataset&&e.target.dataset.m;
  if(m&&e.target.closest('#anMetric')){anMetric=m;renderAnalytics();return}
  const bar=e.target.closest&&e.target.closest('.bar');if(!bar||!anData)return;
  const i=+bar.dataset.i;
  document.querySelectorAll('#anBody .bar').forEach(b=>b.classList.toggle('sel',b===bar));
  if(bar.dataset.chart==='daily'){
    const s=anData.series[i],dt=new Date(s.date+'T00:00:00').toLocaleDateString('en-GB',{weekday:'short',day:'numeric',month:'short'});
    $('anCap').innerHTML='<b>'+safe(dt)+'</b> · '+safe(money(s.revenue))+' · '+s.keys+' key'+(s.keys===1?'':'s')+' · '+s.orders+' order'+(s.orders===1?'':'s')+' · top-ups '+safe(money(s.topups));
  }else{
    const h=i%12===0?12:i%12;$('anCapH').innerHTML='<b>'+h+(i<12?' AM':' PM')+'</b> · '+anData.hours[i]+' order'+(anData.hours[i]===1?'':'s');
  }
});

/* ===== Discord alerts (admin) ===== */
function renderDiscord(){
  if(!S||S.role!=='admin'||!S.discord)return;
  loadBackupHours();
  [['hookOrders','orders'],['hookOnline','online'],['hookBackup','backup']].forEach(([id,k])=>{const el=$(id);if(document.activeElement!==el&&!el.dataset.dirty)el.value=S.discord[k]||''});
}
['hookOrders','hookOnline','hookBackup'].forEach(id=>$(id).addEventListener('input',()=>{$(id).dataset.dirty='1'}));
async function saveDiscord(quiet){
  const r=await api('/api/admin/discord',{orders:$('hookOrders').value.trim(),online:$('hookOnline').value.trim(),backup:$('hookBackup').value.trim()});
  if(!r.ok){$('discordMsg').textContent=r.data.error||'Could not save.';return false}
  ['hookOrders','hookOnline','hookBackup'].forEach(id=>delete $(id).dataset.dirty);
  if(!quiet){$('discordMsg').textContent='Saved.';toast('Discord links saved.')}
  await refresh(true);return true;
}
async function testDiscord(kind){
  if(!(await saveDiscord(true)))return;
  $('discordMsg').textContent='Sending test…';
  const r=await api('/api/admin/discord/test',{kind});
  const msg=r.ok?'Test sent. Check your Discord channel.':(r.data.message||r.data.error||'Test failed.');
  $('discordMsg').textContent=msg;toast(msg);
}

async function loadBackupHours(){
  if(window._bhLoaded)return; window._bhLoaded=1;
  const r=await fetch('/api/admin/backup-schedule',{headers:{'X-Token':token}});
  if(r.ok){const d=await r.json();$('backupHours').value=d.hours}
}
async function saveBackupSchedule(){
  const hours=parseFloat($('backupHours').value);
  const r=await fetch('/api/admin/backup-schedule',{method:'POST',headers:{'Content-Type':'application/json','X-Token':token},body:JSON.stringify({hours})});
  const d=await r.json();
  $('discordMsg').textContent=r.ok?'Backup schedule saved: every '+d.hours+' hours.':(d.error||'Could not save.');
}
async function backupNow(){
  if(!(await saveDiscord(true)))return;
  $('discordMsg').textContent='Sending backup…';
  const r=await fetch('/api/admin/backup-now',{method:'POST',headers:{'X-Token':token}});
  const d=await r.json();
  $('discordMsg').textContent=d.message||d.error||'Done.';
}

/* ===== heartbeat: keeps "online now" accurate ===== */
setInterval(()=>{if(token&&current&&!document.hidden)api('/api/ping',{})},60000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&token&&current)api('/api/ping',{})});

applyCur();


function saveFinPerms(){
  const body={};
  ["products","subs","keys","resellers","balance","prices"].forEach(k=>{body[k]=$("fp-"+k).checked});
  api("/api/admin/financial-perms",body).then(r=>{
    toast(r.ok?"Financial admin permissions saved.":(r.data.error||"Could not save."));
    if(r.ok){["products","subs","keys","resellers","balance","prices"].forEach(k=>{$("fp-"+k).dataset.dirty=""});refresh(false)}
  });
}
function applyRoleUI(){
  applyAccountUI();
  if(!S||!current)return;
  const role=S.role,isAdmin=role==="admin",isStaff=isAdmin||role==="financial",perms=S.perms||{};
  document.querySelectorAll(".admin-only").forEach(x=>{x.style.display=isAdmin?"":"none"});
  document.querySelectorAll(".staff-only").forEach(x=>{x.style.display=isStaff?"":"none"});
  document.querySelectorAll(".reseller-only").forEach(x=>{x.style.display=role==="reseller"?"":"none"});
  if(role==="customer")document.querySelectorAll('[data-page="vps"]').forEach(x=>x.style.display="none");
  if(S.sub)document.querySelectorAll('[data-page="subres"]').forEach(x=>x.style.display="none");
  (S.hidden_products||[]).forEach(k=>{const sel={glory:'[data-page="gloryshop"]',likes:'[data-page="likes"]',keys:'[data-page="generator"],[data-page="keys"]'}[k];if(sel)document.querySelectorAll(sel).forEach(x=>x.style.display='none')});
  if(role==="customer")document.querySelectorAll('[data-page="vps"]').forEach(x=>x.style.display="none");
  document.querySelectorAll("[data-perm]").forEach(x=>{x.style.display=(isAdmin||(role==="financial"&&perms[x.dataset.perm]))?"":"none"});
  if(isAdmin){["products","subs","keys","resellers","balance","prices"].forEach(k=>{const el=$("fp-"+k);if(el&&!el.dataset.dirty)el.checked=!!perms[k]})}
}

function welcomeSplash(name){
  const d=document.createElement("div");d.className="welcome-splash";
  d.innerHTML='<div class="ws-inner"><div class="ws-logo">SHADOWXCHEATZZ</div><div class="ws-name">Welcome back, '+safe(name||"")+'</div><div class="ws-bar"><span></span></div></div>';
  document.body.appendChild(d);
  setTimeout(()=>d.classList.add("out"),1300);
  setTimeout(()=>d.remove(),1800);
}

const VPS_TABS={buy:"vpsBuy",panel:"vpsPanelTab",manage:"vpsManage"};
const VPS_RATE=350;
let vpsSel={slots:1,ram:0};
let vpsDraft=null;
function vpsTab(t){
  Object.keys(VPS_TABS).forEach(k=>{$(VPS_TABS[k]).style.display=k===t?"":"none"});
  document.querySelectorAll(".vps-tab").forEach(b=>b.classList.toggle("active",b.dataset.vtab===t));
}
function vpsFmtLeft(sec){
  if(sec<=0)return "expired";
  const d=Math.floor(sec/86400),h=Math.floor(sec%86400/3600),m=Math.floor(sec%3600/60),s=Math.floor(sec%60);
  return (d?d+"d ":"")+String(h).padStart(2,"0")+"h "+String(m).padStart(2,"0")+"m "+String(s).padStart(2,"0")+"s";
}
setInterval(()=>{document.querySelectorAll("[data-exp]").forEach(el=>{el.textContent=vpsFmtLeft(Number(el.dataset.exp)-Date.now()/1000)})},1000);
function vpsCfg(){return (S&&S.vpsConfig)||{slots:[1,2,3,5,10],ram:[]}}
function vpsSetSlots(n){vpsSel.slots=n;vpsRefreshUI()}
function vpsSetRam(i){vpsSel.ram=i;vpsRefreshUI()}
function vpsRefreshUI(){
  if(!S||!$("vpsSlots"))return;
  const cfg=vpsCfg();
  if(!cfg.slots.includes(vpsSel.slots))vpsSel.slots=cfg.slots[0]||1;
  if(vpsSel.ram>=cfg.ram.length)vpsSel.ram=0;
  $("vpsSlots").innerHTML=cfg.slots.map(n=>'<button type="button" class="vps-slot'+(n===vpsSel.slots?' on':'')+'" onclick="vpsSetSlots('+n+')"><b>'+n+'</b><span>App slot'+(n>1?'s':'')+'</span></button>').join("");
  $("vpsRam").innerHTML=cfg.ram.map((t,i)=>'<button type="button" class="vps-ramopt'+(i===vpsSel.ram?' on':'')+'" onclick="vpsSetRam('+i+')"><span class="vps-tag">OPTION '+(i+1)+'</span><b>'+safe(t.label)+' Dedicated RAM</b><span class="vps-price">Rs '+Number(t.price).toLocaleString()+' <small>/ app</small></span></button>').join("")||'<div class="muted">No RAM tiers yet.</div>';
  const t=cfg.ram[vpsSel.ram];
  const months=Number($("vpsMonths").value||1);
  const user=$("vpsUser").value.trim();
  const per=t?Number(t.price):0;
  const total=t?vpsSel.slots*per*months:0;
  const walletRs=Math.round(Number(S.balance||0)*VPS_RATE);
  $("vpsSumUser").textContent=user||"–";
  $("vpsSumSlots").textContent=vpsSel.slots+" slot(s)";
  $("vpsSumRam").textContent=t?t.label:"–";
  $("vpsSumMonths").textContent=months+" month"+(months>1?"s":"");
  $("vpsSumPer").textContent=t?"Rs "+per.toLocaleString()+" / app":"–";
  $("vpsTotal").textContent="Rs "+Math.round(total).toLocaleString();
  $("vpsWallet").textContent="Rs "+walletRs.toLocaleString();
  $("vpsSumWallet").textContent="Rs "+walletRs.toLocaleString();
  $("vpsSumAfter").textContent="Rs "+Math.round(walletRs-total).toLocaleString();
  $("vpsSubmitBtn").textContent="Create VPS • Rs "+Math.round(total).toLocaleString();
}
function vpsSubmit(){
  const cfg=vpsCfg(), t=cfg.ram[vpsSel.ram];
  if(!t){toast("No RAM tiers available yet.");return}
  const body={username:$("vpsUser").value.trim(),password:$("vpsPass").value,slots:vpsSel.slots,ram_id:t.id,months:Number($("vpsMonths").value)};
  api("/api/vps/order",body).then(r=>{
    if(!r.ok){toast(r.data.error||"Could not create VPS.");return}
    $("vpsPass").value="";
    toast("Submitted. Waiting for admin approval.");
    vpsTab("panel");
    refresh(true);
  });
}
function vpsOrderCard(o){
  const active=o.status==="active";
  let pill;
  if(o.status==="pending")pill='<span class="vps-pill pend">PENDING</span>';
  else if(active)pill='<button class="vps-active" type="button" style="width:auto;padding:8px 16px">ACTIVE</button>';
  else if(o.status==="expired")pill='<span class="vps-pill off">EXPIRED</span>';
  else pill='<span class="vps-pill rej">'+safe(String(o.status).toUpperCase())+'</span>';
  let info="";
  if(active)info='<div class="muted" style="margin-top:10px"><span data-exp="'+o.expires+'">'+vpsFmtLeft(o.expires-Date.now()/1000)+'</span> left &middot; Expires '+new Date(o.expires*1000).toLocaleDateString()+'</div>';
  else if(o.status==="pending")info='<div class="muted" style="margin-top:10px">Waiting for admin approval</div>';
  let btn="";
  if(active)btn=S.vpsPanelUrl?'<a class="btn primary wide" href="'+safe(S.vpsPanelUrl)+'" target="_blank" rel="noopener" style="display:block;text-align:center;margin-top:12px">Open VPS panel</a>':'<div class="muted" style="margin-top:12px">VPS panel link will be added soon.</div>';
  return '<div class="vps-card"><div class="vps-top"><div><b class="vps-user">'+safe(o.vps_user)+'</b><div class="muted" style="font-size:13px">'+safe(o.plan_name)+' &middot; '+o.months+' month(s)</div></div>'+pill+'</div>'+info+btn+'</div>';
}
function renderVps(){
  if(!S||!$("vpsMine"))return;
  vpsRefreshUI();
  const orders=S.vpsOrders||[];
  $("vpsMine").innerHTML=orders.length?orders.map(vpsOrderCard).join(""):'<div class="muted">No VPS accounts yet. Create one from the Create New VPS tab.</div>';
  if(S.role==="admin")renderVpsManage();
}
function renderVpsManage(){
  if(!vpsDraft)vpsDraft=JSON.parse(JSON.stringify(vpsCfg()));
  if(document.activeElement!==$("vpsSlotsIn"))$("vpsSlotsIn").value=vpsDraft.slots.join(",");
  $("vpsAdminRam").innerHTML=vpsDraft.ram.map((t,i)=>
    '<div class="vps-row"><span>'+safe(t.label)+' &middot; Reseller Rs '+Number(t.price).toLocaleString()+' &middot; Customer Rs '+Number(t.customer_price!==undefined?t.customer_price:t.price).toLocaleString()+' / app / month</span><button class="btn" type="button" onclick="vpsDelTier('+i+')">Remove</button></div>'
  ).join("")||'<div class="muted">No tiers yet.</div>';
  $("vpsAdminOrders").innerHTML=(S.vpsOrders||[]).map((o,i)=>
    '<div class="vps-row"><span>'+safe(o.user)+' &middot; '+safe(o.vps_user)+' &middot; '+safe(o.plan_name)+' &middot; '+o.months+' mo &middot; <b>'+safe(o.status)+'</b></span>'
    +(o.status==="pending"?'<span><button class="btn primary" type="button" onclick="vpsApprove('+i+')">Approve</button> <button class="btn" type="button" onclick="vpsReject('+i+')">Reject</button></span>':'')+'</div>'
  ).join("")||'<div class="muted">No orders yet.</div>';
  if(document.activeElement!==$("vpsPanelUrlIn"))$("vpsPanelUrlIn").value=S.vpsPanelUrl||"";
}
function vpsAddTier(){
  const label=$("vpsNewLabel").value.trim(),v=Number($("vpsNewVal").value),unit=$("vpsNewUnit").value,price=Number($("vpsNewPrice").value);
  if(!label||!(v>0)||!(price>=0)){toast("Enter a label, size and price.");return}
  const mb=unit==="GB"?Math.round(v*1024):Math.round(v);
  vpsDraft.ram.push({id:"",label:label,mb:mb,price:price,customer_price:(document.getElementById("vpsNewCPrice").value!==""?Number(document.getElementById("vpsNewCPrice").value):price)});
  ["vpsNewLabel","vpsNewVal","vpsNewPrice","vpsNewCPrice"].forEach(id=>{$(id).value=""});
  renderVpsManage();
}
function vpsDelTier(i){vpsDraft.ram.splice(i,1);renderVpsManage()}
function vpsSaveConfig(){
  const typed=$("vpsSlotsIn").value.split(",").map(x=>parseInt(x.trim(),10)).filter(x=>x>0);
  const body={slots:typed.length?typed:vpsDraft.slots,ram:vpsDraft.ram};
  api("/api/vps/config",body).then(r=>{
    toast(r.ok?"Slots, RAM and prices saved.":(r.data.error||"Could not save."));
    if(r.ok)vpsDraft=null;
    refresh(true);
  });
}
function vpsApprove(i){
  const o=S.vpsOrders[i];
  api("/api/vps/orders/"+o.id+"/approve",{}).then(r=>{toast(r.ok?"Approved. Timer started.":(r.data.error||"Could not approve.")); refresh(true)});
}
function vpsReject(i){
  const o=S.vpsOrders[i];
  if(!confirm("Reject this order and refund the customer?"))return;
  api("/api/vps/orders/"+o.id+"/reject",{}).then(r=>{toast(r.ok?"Order rejected and refunded.":(r.data.error||"Could not reject.")); refresh(true)});
}
function vpsSaveUrl(){
  api("/api/vps/settings",{panel_url:$("vpsPanelUrlIn").value.trim()}).then(r=>{toast(r.ok?"Panel link saved.":(r.data.error||"Could not save.")); refresh(true)});
}
function notifyNew(){
  if(!S||!S.notifications||!S.notifications.length)return;
  const list=S.notifications;S.notifications=[];
  list.forEach(n=>toast(n.message));
  api("/api/notifications/read",{});
}

const THEME_VARS=[["--bg","Background"],["--panel","Panels"],["--line","Borders"],["--txt","Text"],["--mut","Muted text"],["--acc","Accent"],["--acc2","Accent dark"],["--red","Danger"],["--ok","Success"]];
const THEME_DEF={"--bg":"#0a0614","--panel":"#120b22","--line":"#2a1c4a","--txt":"#ece8ff","--mut":"#8f84b4","--acc":"#8b5cf6","--acc2":"#6d28d9","--red":"#ff3b5c","--ok":"#22c55e"};
function applyColors(colors){
  const r=document.documentElement.style;
  THEME_VARS.forEach(([v])=>r.removeProperty(v));
  Object.keys(colors||{}).forEach(k=>r.setProperty(k,colors[k]));
}
function renderThemeRows(colors){
  const box=$("themeRows"); if(!box)return;
  box.innerHTML=THEME_VARS.map(([v,label])=>'<label style="display:flex;align-items:center;justify-content:space-between;margin:8px 0">'+label+'<input type="color" id="tc'+v+'" value="'+((colors&&colors[v])||THEME_DEF[v])+'" oninput="previewServerTheme()" style="width:56px;height:36px;border:0;background:none;padding:0"></label>').join("");
}
function themeFromRows(){const c={};THEME_VARS.forEach(([v])=>{c[v]=$("tc"+v).value});return c}
function previewServerTheme(){applyColors(themeFromRows())}
function saveServerTheme(){
  const colors=themeFromRows();
  api("/api/theme",{colors:colors}).then(r=>{
    toast(r.ok?"Colours saved for all users.":(r.data.error||"Could not save."));
    if(r.ok)applyColors(colors);
  });
}
function resetServerTheme(){
  api("/api/theme",{colors:{}}).then(r=>{
    toast(r.ok?"Colours reset to default.":(r.data.error||"Could not reset."));
    if(r.ok){applyColors({});renderThemeRows({})}
  });
}
function loadServerTheme(){
  fetch("/api/theme").then(r=>r.json()).then(d=>{applyColors(d.colors||{});renderThemeRows(d.colors||{})}).catch(()=>{});
}
loadServerTheme();

/* FFGlory reseller storefront */
let gloryStoreData=[],gloryAdminDraft=[];
function gloryMoney(v){return 'Rs '+Number(v||0).toLocaleString(undefined,{maximumFractionDigits:2})}
function renderGloryNotices(all){
  let box=$('gloryNoticeBox');
  if(!box){box=document.createElement('div');box.id='gloryNoticeBox';const cards=$('gloryStoreCards');if(cards)cards.parentNode.insertBefore(box,cards)}
  box.innerHTML=all.filter(x=>x.notice).map(x=>'<div class="notice"><b>'+ffgEsc(x.region_name)+':</b> '+ffgEsc(x.notice)+'</div>').join('');
  const sel=$('gloryNoticeRegion');
  if(sel)sel.innerHTML=all.map(x=>'<option value="'+ffgEsc(x.id)+'">'+ffgEsc(x.region_name)+'</option>').join('');
}
async function saveGloryNotice(){
  const r=await api('/api/ffglory/store/notice',{region_id:$('gloryNoticeRegion').value,message:$('gloryNoticeText').value.trim()});
  $('gloryNoticeMsg').textContent=r.ok?'Notice saved.':(r.data.error||'Could not save notice.');
  if(r.ok)loadGloryStore();
}
async function loadGloryStore(){const status=$('gloryStoreStatus');if(status)status.textContent='Refreshing regions…';const r=await api('/api/ffglory/store');if(!r.ok){if(status)status.textContent=r.data.error||'Store unavailable.';return}renderGloryNotices(r.data.regions||[]);gloryStoreData=(r.data.regions||[]).filter(x=>x.enabled!==false);$('gloryWallet').textContent=money(S&&S.balance);$('gloryRegionCount').textContent=gloryStoreData.length;const sel=$('gloryBuyRegion'),old=sel.value;sel.innerHTML=gloryStoreData.map(x=>'<option value="'+ffgEsc(x.id)+'">'+ffgEsc(x.region_name)+' · '+ffgEsc(x.tier)+' · '+gloryMoney(x.price_rs)+'</option>').join('')||'<option value="">No regions enabled</option>';if(gloryStoreData.some(x=>x.id===old))sel.value=old;$('gloryStoreCards').innerHTML=gloryStoreData.map(x=>'<div class="download-item"><b>'+ffgEsc(x.region_name)+' · '+ffgEsc(x.tier)+'</b><strong>'+gloryMoney(x.price_rs)+'</strong></div>').join('')||'<div class="empty">No regions enabled.</div>';$('gloryStoreStatus').textContent='Store refreshed. Auto-refresh every 60 seconds.';updateGloryBuyPrice()}
function updateGloryBuyPrice(){const x=gloryStoreData.find(v=>v.id===$('gloryBuyRegion').value);$('gloryBuyPrice').textContent=x?'Price: '+gloryMoney(x.price_rs)+' · '+x.tier+' credit':'Choose a region.'}
$('gloryBuyRegion')?.addEventListener('change',updateGloryBuyPrice);
async function buyGloryGroup(){const region=$('gloryBuyRegion').value,clan_id=$('gloryBuyClan').value.trim();if(!region||!clan_id)return toast('Choose a region and enter clan ID.');if(!/^[A-Za-z0-9_-]{1,40}$/.test(clan_id))return toast('Invalid clan ID.');const x=gloryStoreData.find(v=>v.id===region);if(!x)return toast('Refresh regions first.');if(!confirm('Launch '+x.region_name+' for '+gloryMoney(x.price_rs)+'?'))return;const b=document.querySelector('#gloryshop button[onclick="buyGloryGroup()"]');if(b)b.disabled=true;$('gloryBuyMsg').textContent='Checking upstream credits…';try{const r=await api('/api/ffglory/store/buy',{region,clan_id,request_id:(crypto.randomUUID?crypto.randomUUID():String(Date.now())+Math.random())});$('gloryBuyMsg').textContent=r.ok?'Launched! Group ID: '+r.data.group_id+' · Charged '+gloryMoney(r.data.charged):(r.data.error||'Purchase failed.');if(r.ok){$('gloryBuyClan').value='';await refresh(true);await loadGloryStore();await loadGloryOrders()}}finally{if(b)b.disabled=false}}
function ffgStatusMarkup(status){const v=String(status||'unknown').toLowerCase();const on=['active','running','online','enabled','started'].includes(v);return '<span class="ffg-status"><i class="ffg-dot '+(on?'online':'offline')+'"></i>'+(on?'ONLINE':'OFFLINE')+'</span> <span class="muted">('+ffgEsc(status||'Not reported')+')</span>'}
function invDash(v){return (v===null||v===undefined||v==='')?'—':ffgEsc(String(v))}
function invoicePage(o){
  const cards=(o.highlights||[]).map(h=>'<div class="hl '+h.cls+'"><div class="hl-l">'+ffgEsc(h.label)+'</div><div class="hl-v">'+invDash(h.value)+'</div></div>').join('<div class="arrow">&rarr;</div>');
  const meta=(o.meta||[]).map(([k,v])=>'<div><small>'+ffgEsc(k)+'</small><b>'+invDash(v)+'</b></div>').join('');
  const rows=(o.rows||[]).map(([k,v])=>'<tr><td>'+ffgEsc(k)+'</td><td>'+invDash(v)+'</td></tr>').join('');
  return '<!doctype html><html><head><meta charset="utf-8"><title>'+ffgEsc(o.title)+' '+ffgEsc(o.number)+'</title><style>'
    +'body{font-family:Segoe UI,Arial,sans-serif;background:#f4f1fb;margin:0;padding:28px;color:#1f1733}'
    +'.card{max-width:820px;margin:0 auto;background:#fff;border-radius:18px;overflow:hidden;box-shadow:0 10px 40px rgba(60,20,120,.18)}'
    +'.band{background:linear-gradient(90deg,#7c3aed,#a855f7);color:#fff;padding:26px 30px;display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap}'
    +'.band h1{margin:0;font-size:26px;letter-spacing:.5px}.band .sub{color:#ede9fe;font-size:13px;margin-top:4px}'
    +'.idbox{background:#fff;color:#4c1d95;border-radius:14px;padding:14px 18px;text-align:right;min-width:220px}'
    +'.idbox small{display:block;color:#7c3aed;font-weight:800;letter-spacing:1.2px;font-size:11px}'
    +'.idbox code{display:block;font-family:Consolas,Menlo,monospace;font-size:21px;font-weight:800;letter-spacing:1px;margin-top:4px;user-select:all;word-break:break-all}'
    +'.body{padding:26px 30px}.meta{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:20px}'
    +'.meta div{background:#f5f3ff;border-radius:12px;padding:10px 14px;min-width:150px;flex:1}'
    +'.meta small{display:block;color:#6b5b95;font-size:11px;text-transform:uppercase;letter-spacing:.8px}.meta b{font-size:15px;word-break:break-word}'
    +'.hls{display:flex;align-items:center;gap:12px;margin:6px 0 24px}'
    +'.hl{flex:1;border-radius:16px;padding:20px;text-align:center}'
    +'.hl-l{font-size:12px;font-weight:800;letter-spacing:1px;text-transform:uppercase}'
    +'.hl-v{font-size:38px;font-weight:900;margin-top:4px}'
    +'.hl.before{background:#eef2ff;color:#3730a3}'
    +'.hl.after{background:linear-gradient(135deg,#dcfce7,#bbf7d0);color:#166534}'
    +'.arrow{font-size:30px;color:#7c3aed;font-weight:900}'
    +'table{width:100%;border-collapse:collapse}td{padding:12px 6px;border-bottom:1px solid #ece8f7;font-size:14px}'
    +'td:first-child{color:#6b5b95;width:38%}td:last-child{font-weight:700;word-break:break-word}'
    +'.foot{background:#faf8ff;padding:16px 30px;color:#6b5b95;font-size:12px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px}'
    +'.btnrow{text-align:center;padding:18px}.btnrow button{background:#7c3aed;color:#fff;border:0;border-radius:10px;padding:11px 20px;font-weight:700;cursor:pointer}'
    +'@media print{body{background:#fff;padding:0}.card{box-shadow:none}.btnrow{display:none}}'
    +'</style></head><body><div class="card">'
    +'<div class="band"><div><h1>'+ffgEsc(o.title)+'</h1><div class="sub">Date: '+invDash(o.date)+'</div></div>'
    +'<div class="idbox"><small>'+ffgEsc(o.idLabel)+'</small><code>'+invDash(o.number)+'</code></div></div>'
    +'<div class="body"><div class="meta">'+meta+'</div>'
    +(cards?'<div class="hls">'+cards+'</div>':'')
    +'<table>'+rows+'</table></div>'
    +'<div class="foot"><span>'+ffgEsc(o.footer||'Thank you for your business.')+'</span><span>'+ffgEsc(o.website||'')+'</span></div>'
    +'<div class="btnrow"><button onclick="window.print()">Print / Save as PDF</button></div>'
    +'</div></body></html>';
}
function openInvoiceWindow(win,html){if(win){win.document.open();win.document.write(html);win.document.close()}}
async function loadGloryOrders(){const box=$('gloryMyOrders');if(!box)return;const r=await api('/api/ffglory/store/orders');if(!r.ok){box.textContent=r.data.error||'Could not load orders.';return}const rows=r.data.orders||[];box.innerHTML=rows.length?rows.map(o=>{const g=encodeURIComponent(o.group_id);return '<div class="download-item"><div style="flex:1;min-width:180px"><b>'+ffgEsc(o.region_name)+' · '+ffgEsc(o.clan_id)+'</b><div class="muted">Group: '+ffgEsc(o.group_id)+' · '+ffgEsc(o.created)+'</div><div>'+ffgStatusMarkup(o.status)+'</div><div class="muted" data-guild="'+ffgEsc(o.group_id)+'">Loading guild details…</div></div><button class="btn" onclick="gloryOwnAction(decodeURIComponent(\''+g+'\'),\'get-glory\')">Glory</button><button class="btn" onclick="gloryOwnAction(decodeURIComponent(\''+g+'\'),\'restart\')">Reset / Restart</button><button class="btn" onclick="gloryOwnAction(decodeURIComponent(\''+g+'\'),\'stop\')">Stop</button><button class="btn primary" onclick="openGloryInvoice(decodeURIComponent(\''+g+'\'))">Invoice</button></div>'}).join(''):'<div class="empty">No groups yet.</div>';
  rows.forEach(o=>fillGuildLine(o.group_id));}
async function fillGuildLine(gid){
  const r=await api('/api/ffglory/invoice/'+encodeURIComponent(gid));
  const el=[...document.querySelectorAll('[data-guild]')].find(x=>x.dataset.guild===gid);
  if(!el)return;
  if(!r.ok){el.textContent='Guild details unavailable right now.';return}
  const v=r.data.invoice,parts=[];
  if(v.guild_name)parts.push('Guild: '+v.guild_name);
  if(v.guild_level!=null&&v.guild_level!=='')parts.push('Level '+v.guild_level);
  if(v.server)parts.push('Server '+v.server);
  parts.push('Bots: '+v.bots);
  el.textContent=parts.join(' · ');
}
async function openGloryInvoice(gid){
  const win=window.open('','_blank');
  const r=await api('/api/ffglory/invoice/'+encodeURIComponent(gid));
  if(!r.ok){if(win)win.close();return toast(r.data.error||'Could not create invoice.')}
  const v=r.data.invoice;
  openInvoiceWindow(win,invoicePage({
    title:'Invoice',idLabel:'INVOICE NO',number:v.invoice_no,date:v.date,website:v.website,
    footer:'Thank you for your business. Keep this invoice for your records.',
    meta:[['Billed to',v.seller],['Role',v.seller_role],['Server',v.server],['Guild ID',v.guild_id]],
    rows:[['Guild name',v.guild_name],['Guild level',v.guild_level],['Bots in this launch',v.bots],['Launched',v.launched_at],['Group ID',v.group_id],['Status',v.status]]
  }));
}

async function loadGloryActivity(){const box=$('gloryMyActivity');if(!box)return;const r=await api('/api/ffglory/store/activity');if(!r.ok){box.textContent=r.data.error||'Could not load activity.';return}const rows=r.data.activity||[];box.innerHTML=rows.length?rows.map(a=>'<div class="ffg-log"><b>'+ffgEsc(a.action)+'</b> · '+ffgEsc(a.group_id)+'<div class="muted">'+ffgEsc(a.detail)+' · '+ffgEsc(a.created)+'</div></div>').join(''):'<div class="empty">No group activity recorded yet.</div>'}
async function gloryOwnAction(group_id,action){if(!confirm(action.toUpperCase()+' this group?'))return;const r=await api('/api/ffglory/store/group-action',{group_id,action});if(!r.ok)return toast(r.data.error||'Action failed.');if(action==='get-glory')alert(JSON.stringify(r.data,null,2));else toast('Group action completed.');loadGloryOrders()}
async function loadGloryAdminConfig(){const box=$('gloryAdminPrices');if(!box)return;box.textContent='Loading upstream balance and regions…';const r=await api('/api/ffglory/store/admin');if(!r.ok){box.textContent=r.data.error||'Could not load.';return}gloryAdminDraft=r.data.regions||[];$('gloryAdminBalance').textContent='Your FFGlory credits · Basic: '+r.data.account.basic_credits+' · Premium: '+r.data.account.premium_credits;box.innerHTML=gloryAdminDraft.map((x,i)=>'<div class="vps-row"><div style="flex:1"><b>'+ffgEsc(x.region_name)+'</b><div class="muted">'+ffgEsc(x.tier)+' · '+ffgEsc(x.region_code)+'</div></div><div style="display:flex;flex-direction:column;gap:4px"><span class="muted">Reseller Rs</span><input type="number" min="0" step="0.01" value="'+Number(x.price_rs||0)+'" style="width:120px" onchange="gloryAdminDraft['+i+'].price_rs=Number(this.value);queueGloryPriceSave()"></div><div style="display:flex;flex-direction:column;gap:4px"><span class="muted">Customer Rs</span><input type="number" min="0" step="0.01" value="'+Number(x.customer_price_rs||0)+'" style="width:120px" onchange="gloryAdminDraft['+i+'].customer_price_rs=Number(this.value);queueGloryPriceSave()"></div></div>').join('')||'No regions.';}
let gloryPriceSaveTimer=null;function queueGloryPriceSave(){$('gloryAdminMsg').textContent='Unsaved changes. Click Save Prices when you are done.'}
async function saveGloryAdminConfig(){const r=await api('/api/ffglory/store/admin',{regions:gloryAdminDraft});$('gloryAdminMsg').textContent=r.ok?'All prices saved.':(r.data.error||'Save failed.');if(r.ok){loadGloryStore()}}
setInterval(()=>{if(S&&document.getElementById('gloryshop')?.classList.contains('active')){loadGloryStore();loadGloryOrders();loadGloryActivity()}if(S&&S.role==='admin'&&document.getElementById('ffglory')?.classList.contains('active'))loadFFGlory()},20000);

/* FFGlory integration (server-side credentials; admin-only actions) */
function ffgEsc(v){return safe(String(v===undefined||v===null?'':v))}
async function loadFFGlory(){
  const status=$('ffgStatus');if(status)status.textContent='Refreshing FFGlory groups and account…';
  const r=await api('/api/ffglory/overview');
  if(!r.ok){if(status)status.textContent=r.data.error||'Could not connect to FFGlory.';return}
  const d=r.data,me=d.account||{};
  $('ffgBasic').textContent=me.basic_credits??'—';$('ffgPremium').textContent=me.premium_credits??'—';$('ffgMax').textContent=me.max_groups??'—';
  status.textContent='Connected as '+(me.username||'FFGlory account')+' · Last refresh '+new Date().toLocaleTimeString();
  const regions=(d.pricing&&d.pricing.regions)||[],sel=$('ffgRegion'),old=sel.value;
  sel.innerHTML=regions.filter(x=>x.enabled!==false).map(x=>'<option value="'+ffgEsc(x.id)+'">'+ffgEsc(x.region_name)+' ('+ffgEsc(x.region_code||x.id)+') · '+ffgEsc(x.tier)+'</option>').join('')||'<option value="">No enabled regions</option>';
  if(regions.some(x=>x.id===old))sel.value=old;
  const groups=d.groups||[];
  renderGloryGroups(groups);
  const own=d.resellerOrders||[];
  $('ffgResellerGroups').innerHTML=own.length?own.map(o=>'<div class="download-item"><div style="flex:1;min-width:180px"><b>'+ffgEsc(o.user)+' · '+ffgEsc(o.region_name)+'</b><div class="muted">Client / Clan: '+ffgEsc(o.clan_id)+' · Group: '+ffgEsc(o.group_id)+' · '+ffgEsc(o.created)+'</div>'+ffgStatusMarkup(o.status)+'</div><div class="drawer-actions"><button class="btn" onclick="ffgGroupAction(\''+ffgEsc(o.group_id)+'\',\'restart\')">Reset</button><button class="btn" onclick="ffgGroupAction(\''+ffgEsc(o.group_id)+'\',\'stop\')">Stop</button><button class="btn danger" onclick="ffgGroupAction(\''+ffgEsc(o.group_id)+'\',\'delete\')">Delete</button></div></div>').join(''):'<div class="empty">No reseller purchases recorded yet.</div>';
  const acts=d.activity||[];
  $('ffgActivity').innerHTML=acts.length?acts.map(a=>'<div class="ffg-log"><b>'+ffgEsc(a.user)+'</b> · '+ffgEsc(a.action)+' · '+ffgEsc(a.group_id)+'<div class="muted">'+ffgEsc(a.detail)+' · '+ffgEsc(a.created)+'</div></div>').join(''):'<div class="empty">No group activity recorded yet.</div>';
  const coupons=d.coupons||[];
  $('ffgCoupons').innerHTML=coupons.length?coupons.map(c=>'<div class="download-item"><div><b class="mono">'+ffgEsc(c.code)+'</b><div class="muted">Basic: '+ffgEsc(c.basic_credits)+' · Premium: '+ffgEsc(c.premium_credits)+' · '+ffgEsc(c.status)+'</div></div>'+(c.status==='active'?'<button class="btn danger" onclick="cancelFFGloryCoupon(\''+ffgEsc(c.code)+'\')">Cancel</button>':'')+'</div>').join(''):'<div class="muted">No coupons found.</div>';
  $('ffgPricing').innerHTML=regions.length?'<div class="tablewrap"><table><thead><tr><th>Region</th><th>Tier</th><th>Status</th></tr></thead><tbody>'+regions.map(x=>'<tr><td>'+ffgEsc(x.region_name)+' ('+ffgEsc(x.region_code||x.id)+')</td><td>'+ffgEsc(x.tier)+'</td><td>'+(x.enabled?'Enabled':'Disabled')+'</td></tr>').join('')+'</tbody></table></div><div class="muted" style="margin-top:8px">Basic: $'+ffgEsc(d.pricing.basic_credit_usd)+' / credit · Premium: $'+ffgEsc(d.pricing.premium_credit_usd)+' / credit</div>':'No pricing data.';
}
async function launchFFGloryGroup(){
 const region=$('ffgRegion').value,clan_id=$('ffgClan').value.trim();
 if(!region||!clan_id)return toast('Select a region and enter a clan ID.');
 if(!confirm('Launch a Glory group? FFGlory will deduct one credit.'))return;
 const r=await api('/api/ffglory/groups',{region,clan_id});
 $('ffgLaunchMsg').textContent=r.ok?'Group launched: '+(r.data.group_id||'success'):(r.data.error||'Could not launch group.');
 if(r.ok){$('ffgClan').value='';await loadFFGlory()}
}
let gloryDetailCache={};
let gloryOpen=new Set();
let gloryGroupsNow=[];
const GG_CREST='<svg viewBox="0 0 64 64" width="52" height="52"><path d="M32 4 L56 12 L56 32 C56 48 44 58 32 62 C20 58 8 48 8 32 L8 12 Z" fill="#6d28d9" stroke="#f5d0fe" stroke-width="2"/><circle cx="32" cy="30" r="11" fill="#fbbf24"/><path d="M24 22 L29 26 M40 22 L35 26" stroke="#fde68a" stroke-width="3"/></svg>';
const gpick=(o,keys)=>{for(const k of keys){if(o&&o[k]!==undefined&&o[k]!==null&&o[k]!=='')return o[k]}return undefined};
const gshow=v=>(v===undefined||v===null||v==='')?'—':ffgEsc(v);
function copyText(t){
  if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(t).then(()=>toast('Clan ID copied.'),()=>toast('Copy failed.'));return}
  const i=document.createElement('input');i.value=t;document.body.appendChild(i);i.select();document.execCommand('copy');i.remove();toast('Clan ID copied.');
}
function gloryGroupCard(g,det){
  const loaded=!!det; det=det||{};
  const gl=det.glory||{}, cl=det.clan||{}, dec=cl.decoded||{}, cg=cl.clan_glory||{};
  const gid=ffgEsc(g.group_id);
  const clanId=ffgEsc(g.clan_id||cl.clan_id||'');
  const clanName=String(gpick(dec,['clan_name'])||g.clan_name||'Clan');
  const initials=clanName.split(' ').filter(w=>w).map(w=>w.charAt(0)).join('').slice(0,3).toUpperCase()||'C';
  const on=/run|online|active/i.test(String(g.status||''));
  const level=gpick(dec,['clan_level'])||'1';
  const accts=(gpick(gl,['accounts'])||g.accounts||[]);
  const accountCount=accts.length||g.accounts_count||'—';
  const gg=gshow(gpick(gl,['glory','total_glory','group_glory','value'])??gpick(g,['glory']));
  const open=gloryOpen.has(g.group_id);
  const chips=accts.map(a=>typeof a==='string'?'<div class="gg-chip"><b>'+ffgEsc(a)+'</b></div>':'<div class="gg-chip"><b>'+gshow(gpick(a,['nickname','name']))+'</b><small>'+gshow(gpick(a,['account_id','id']))+'</small></div>').join('');
  const detailBody=!loaded?'<div class="gg-loading"><span></span><span></span><span></span><div class="muted">Loading details…</div></div>':(accts.length?'<div class="gg-chips">'+chips+'</div>':'<div class="muted">No account names returned by FFGlory.</div>');
  return '<div class="gg-card" data-card="'+gid+'">'+
    (on?'<div class="gg-super">★ SUPER SQUAD!</div>':'')+
    '<div class="gg-top"><div class="gg-avatar-box">'+ffgEsc(initials)+'<div class="gg-lvl">LV.'+ffgEsc(level)+'</div></div>'+
      '<div class="gg-namebox"><div class="gg-clan">'+ffgEsc(clanName)+'</div><div class="gg-sub">ID: '+clanId+' | '+ffgEsc(g.region||dec.region||'—')+'</div>'+
      '<div class="gg-copyrow"><button class="gg-copy" type="button" data-copy="'+clanId+'">Copy clan ID</button></div>'+
      '<div class="gg-label">Clan total glory</div><div class="gg-big">'+gshow(gpick(cg,['total_glory']))+'</div></div></div>'+
    '<div class="gg-stats"><div><small>Members</small><b>'+gshow(gpick(dec,['member_num']))+'/'+ffgEsc(gpick(dec,['capacity'])||20)+'</b></div><div><small>Captain</small><b>'+gshow(gpick(dec,['captain_id']))+'</b></div><div><small>Group glory</small><b>'+gg+'</b></div></div>'+
    '<div class="gg-link"><div class="gg-box"><small>Clan</small><b>'+ffgEsc(clanName)+'</b><small>Weekly glory</small><b>'+gshow(gpick(cg,['weekly_glory']))+'</b></div>'+
      '<span class="gg-conn"></span>'+
      '<div class="gg-box run"><small>Running group</small><b>#'+gid+'</b><span class="gg-gl">'+gg+' glory</span></div></div>'+
    '<div class="gg-sec">Group details &amp; controls</div>'+
    '<div class="gg-group">'+
      '<div class="gg-grp-head"><div><small>Group</small><b>'+gid+'</b></div><span class="gg-pill '+(on?'on':'off')+'"><i class="gg-dot"></i>'+(on?'RUNNING':'STOPPED')+'</span></div>'+
      '<div class="gg-grid"><div><small>Region</small><b>'+gshow(g.region||dec.region)+'</b></div><div><small>Accounts</small><b>'+ffgEsc(accountCount)+'</b></div><div><small>Uptime</small><b>'+gshow(g.uptime)+'</b></div><div><small>Last match</small><b>'+gshow(gpick(gl,['last_match','last_match_at']))+'</b></div></div>'+
      '<div class="gg-btns"><button class="btn" type="button" data-act="restart" data-gid="'+gid+'">Restart</button><button class="btn" type="button" data-act="stop" data-gid="'+gid+'">Stop</button><button class="btn" type="button" data-toggle="1" data-gid="'+gid+'">Details</button><button class="btn gg-del" type="button" data-act="delete" data-gid="'+gid+'">Delete</button></div>'+
      '<div class="gg-details'+(open?' open':'')+'">'+detailBody+'</div>'+
    '</div></div>';
}
async function fetchGloryDetail(g){
  const r=await api('/api/ffglory/group-details',{group_id:g.group_id});
  if(!r.ok)return;
  gloryDetailCache[g.group_id]=r.data;
  const el=$('ffgGroups').querySelector('[data-card="'+g.group_id+'"]');
  if(el)el.outerHTML=gloryGroupCard(g,r.data);
}
async function renderGloryGroups(groups){
  const box=$('ffgGroups');
  gloryGroupsNow=groups;
  if(!groups.length){box.innerHTML='<div class="muted">No groups running yet.</div>';return}
  const running=groups.filter(g=>/run|online|active/i.test(String(g.status||''))).length;
  const max=parseInt(($('ffgMax')||{}).textContent,10)||100;
  const pct=Math.min(100,groups.length/max*100);
  box.innerHTML='<div class="gg-cap"><span>Active groups · capacity</span><span>'+groups.length+' / '+max+'</span></div>'+
    '<div class="gg-capbar"><i style="width:'+pct+'%"></i></div>'+
    '<div class="gg-map-head"><span>CLAN · GROUP MAP</span><span>'+running+' running / '+groups.length+' groups</span></div>'+
    groups.map(g=>gloryGroupCard(g,gloryDetailCache[g.group_id])).join('');
  await Promise.all(groups.map(g=>fetchGloryDetail(g)));
}
document.addEventListener('click',e=>{
  const cp=e.target.closest('[data-copy]');
  if(cp){copyText(cp.dataset.copy);return}
  const t=e.target.closest('[data-toggle]');
  if(t){
    const gid=t.dataset.gid;
    if(gloryOpen.has(gid))gloryOpen.delete(gid);else gloryOpen.add(gid);
    t.closest('.gg-card').querySelector('.gg-details').classList.toggle('open');
    if(gloryOpen.has(gid)&&!gloryDetailCache[gid]){const g=gloryGroupsNow.find(x=>x.group_id===gid);if(g)fetchGloryDetail(g)}
    return;
  }
  const b=e.target.closest('[data-act]');
  if(b)ffgGroupAction(b.dataset.gid,b.dataset.act);
});
setInterval(()=>{
  if(document.visibilityState!=='visible'||!S||S.role!=='admin'||!$('ffgGroups'))return;
  const ae=document.activeElement;if(ae&&ae.tagName==='INPUT')return;
  if(document.querySelector('[data-dirty]'))return;
  const gm=$('gloryAdminMsg');if(gm&&gm.textContent.indexOf('Unsaved')===0)return;
  loadFFGlory();
},60000);
async function ffgGroupAction(group_id,action){
 if(['stop','restart','delete'].includes(action)&&!confirm(action.toUpperCase()+' this group?'+(action==='delete'?' This is permanent.':'')))return;
 const r=await api('/api/ffglory/group-action',{group_id,action});
 if(!r.ok)return toast(r.data.error||'FFGlory action failed.');
 if(action==='get-glory'||action==='get-clan-info')alert(JSON.stringify(r.data,null,2));else toast('FFGlory group '+action+' successful.');
 await loadFFGlory();
}
async function createFFGloryCoupon(){
 const basic_credits=Number($('ffgCouponBasic').value)||0,premium_credits=Number($('ffgCouponPremium').value)||0;
 if(basic_credits<0||basic_credits>100||premium_credits<0||premium_credits>20||basic_credits+premium_credits<1)return toast('Enter valid credits (at least one).');
 if(!confirm('Create this coupon? Credits will be deducted immediately.'))return;
 const r=await api('/api/ffglory/coupons',{basic_credits,premium_credits});
 $('ffgCouponMsg').textContent=r.ok?'Created coupon: '+((r.data.coupon||{}).code||'Success'):(r.data.error||'Could not create coupon.');
 if(r.ok)await loadFFGlory();
}
async function cancelFFGloryCoupon(code){
 if(!confirm('Cancel active coupon '+code+'?'))return;
 const r=await api('/api/ffglory/coupon-action',{code});
 if(!r.ok)return toast(r.data.error||'Could not cancel coupon.');
 toast('Coupon cancelled and credits refunded.');await loadFFGlory();
}


/* ===== personal dashboard ===== */
let mdFilter='all',mdData=null;
const mdTime=t=>fmtTime(String(t||'').replace(' ','T'));
async function loadMyDash(){
  const r=await api('/api/my/analytics');
  if(!r.ok)return toast(r.data.error||'Could not load your dashboard.');
  mdData=r.data;renderMyDash();
}
function renderMyDash(){
  const d=mdData;if(!d)return;
  const roleName=d.role==='admin'?'Administrator':d.role==='financial'?'Financial admin':d.role==='reseller'?'Reseller':'Customer';
  $('mdRole').textContent='Role: '+roleName;
  $('mdWeek').textContent=money(d.spent_week);
  $('mdOrders').textContent=d.orders_week;
  $('mdTotal').textContent=money(d.spent_total);
  $('mdTopups').textContent=money(d.topups_total);
  $('mdPending').textContent=d.pending_topups;
  $('mdBal').textContent=money(d.balance);
  const max=Math.max(1,...d.days.map(x=>x.spent));
  $('mdBars').innerHTML=d.days.map(x=>{
    const label=new Date(x.date+'T00:00:00').toLocaleDateString('en-US',{weekday:'short'});
    const h=x.spent?Math.max(4,Math.round(x.spent/max*100)):2;
    return '<div class="md-bar"><em>'+(x.spent?money(x.spent):'')+'</em><i style="height:'+h+'%"></i><small>'+label+'</small></div>';
  }).join('');
  renderMyList();
}
function renderMyList(){
  if(!mdData)return;
  const items=mdData.activity.filter(a=>mdFilter==='all'||a.group===mdFilter);
  $('mdList').innerHTML=items.length?items.map(a=>{
    const cls=a.amount<0?'md-neg':'md-pos';
    const status=a.status&&a.status!=='done'?' · '+safe(a.status):'';
    return '<div class="md-row"><div><b>'+safe(a.title)+'</b><small>'+safe(mdTime(a.time))+status+'</small></div><div class="md-amt '+cls+'">'+(a.amount<0?'−':'+')+money(Math.abs(a.amount))+'</div></div>';
  }).join(''):'<div class="muted">No activity yet.</div>';
}
document.querySelectorAll('.md-f').forEach(b=>b.addEventListener('click',()=>{
  mdFilter=b.dataset.f;
  document.querySelectorAll('.md-f').forEach(x=>x.classList.toggle('active',x===b));
  renderMyList();
}));

/* ===== accounts: menu by role, avatar, register, profile, role changes ===== */
function applyAccountUI(){
  if(!S||!current)return;
  const cust=S.role==='customer';
  const allowed=['vps','gloryshop','topup','profile','mydash'];
  document.querySelectorAll('#settingsMenu .mi[data-page]').forEach(b=>{
    if(b.classList.contains('admin-only')||b.classList.contains('staff-only'))return;
    b.style.display=(!cust||allowed.includes(b.dataset.page))?'':'none';
  });
  document.querySelectorAll('#settingsMenu .drawer-section').forEach(h=>{
    if(h.classList.contains('admin-only')||h.classList.contains('staff-only'))return;
    h.style.display=cust?'none':'';
  });
  document.querySelectorAll('#nav button[data-page]').forEach(b=>{
    if(b.classList.contains('admin-only')||b.classList.contains('staff-only'))return;
    b.style.display=(!cust||allowed.includes(b.dataset.page))?'':'none';
  });
  const genOk=!cust&&(S.role==='admin'||S.inventoryTotal===undefined||S.inventoryTotal>0);
  document.querySelectorAll('[data-page="generator"]').forEach(b=>b.style.display=(genOk&&!(S.hidden_products||[]).includes('keys'))?'':'none');
  setAvatar($('drawerAvatar'),S.avatar,S.name);
}
function setAvatar(el,pic,name){
  if(pic){el.textContent='';el.style.backgroundImage='url('+pic+')';el.style.backgroundSize='cover';el.style.backgroundPosition='center'}
  else{el.style.backgroundImage='';el.textContent=(name||'?').replace(/^[^A-Za-z0-9]+/,'').charAt(0).toUpperCase()||'?'}
}
let authMode='login';
function authTab(mode){
  authMode=mode==='register'?'register':'login';
  const reg=authMode==='register';
  $('loginForm').classList.toggle('hidden',reg);
  $('registerForm').classList.toggle('hidden',!reg);
  $('loginMode').textContent=reg?'REGISTER':'LOGIN';
  $('authCorner').textContent=reg?'LOGIN':'REGISTER';
}
$('registerForm').addEventListener('submit',async e=>{
  e.preventDefault();
  const name=$('regName').value.trim(),email=$('regEmail').value.trim(),pass=$('regPass').value,pass2=$('regPass2').value;
  if(pass!==pass2)return toast('Passwords do not match.');
  const btn=$('regSubmit');btn.disabled=true;
  try{
    const r=await api('/api/register',{name,email,pass});
    if(!r.ok)return toast(r.data.error||'Could not create account.');
    $('registerForm').reset();
    $('loginName').value=name;$('loginPass').value=pass;
    authTab('login');
    toast('Account created. Signing you in…');
    $('loginForm').requestSubmit();
  }finally{btn.disabled=false}
});
let profAvatarData=null;
function loadProfile(){
  if(!S)return;
  $('profName').value=S.name||'';
  $('profEmail').value=S.email||'';
  $('profNew').value='';$('profMsg').textContent='';
  $('profShowName').textContent=S.name||'';
  if($('profHook'))$('profHook').placeholder=S.has_webhook?'Saved. Paste a new link to change it, or type OFF.':'https://discord.com/api/webhooks/...';
  $('profShowRole').textContent=S.role==='admin'?'Administrator':(S.role==='financial'?'Financial admin':(S.sub?'Like subseller':(S.role==='reseller'?'Reseller':'Customer')));
  setAvatar($('profAvatarBig'),S.avatar,S.name);
  profAvatarData=null;$('profPic').value='';$('profPreview').removeAttribute('src');$('profPreview').style.display='none';
}
function profFile(){
  const f=$('profPic').files[0];if(!f)return;
  if(!f.type.startsWith('image/'))return toast('Choose an image file.');
  const img=new Image();
  img.onload=()=>{
    const s=Math.min(1,256/Math.max(img.width||1,img.height||1));
    const cv=document.createElement('canvas');
    cv.width=Math.max(1,Math.round(img.width*s));cv.height=Math.max(1,Math.round(img.height*s));
    cv.getContext('2d').drawImage(img,0,0,cv.width,cv.height);
    profAvatarData=cv.toDataURL('image/jpeg',0.85);
    $('profPreview').src=profAvatarData;$('profPreview').style.display='block';
    URL.revokeObjectURL(img.src);
  };
  img.onerror=()=>{profAvatarData=null;$('profPic').value='';toast('This photo format is not supported here. Please choose a JPG or PNG.')};
  img.src=URL.createObjectURL(f);
}
function profRemovePic(){profAvatarData='';$('profPic').value='';$('profPreview').removeAttribute('src');$('profPreview').style.display='none'}
async function saveProfile(){
  const data={webhook:($('profHook')&&$('profHook').value.trim())||undefined,newName:$('profName').value.trim(),email:$('profEmail').value.trim(),newPass:$('profNew').value};
  if(profAvatarData!==null)data.avatar=profAvatarData;
  const r=await api('/api/profile',data);
  if(!r.ok){$('profMsg').textContent=r.data.error||'Could not save.';return}
  const sess=loadSession();if(sess){sess.name=r.data.name;localStorage.setItem(SESSION_KEY,JSON.stringify(sess))}
  current.name=r.data.name;
  profAvatarData=null;
  toast('Profile saved.');
  await refresh(false);
  loadProfile();
  $('profMsg').textContent='Saved.';
}
async function createSubreseller(){
  const r=await api('/api/subresellers',{name:$('subName').value.trim(),pass:$('subPass').value});
  $('subMsg').textContent=r.ok?'Sub-reseller created.':(r.data.error||'Could not create sub-reseller.');
  if(r.ok){$('subName').value='';$('subPass').value='';loadSubs()}
}
async function loadSubs(listsOnly){
  const r=await api('/api/my/subs');
  if(!r.ok){$('subList').textContent=r.data.error||'Could not load.';return}
  const subs=r.data.subs||[],items=r.data.items||[],sp=r.data.sub_prices||[];
  const cur=CUR==='LKR'?'LKR':'$';
  $('subAmtCur').textContent=cur;$('subPriceCur').textContent=cur;
  const lim=r.data.limit==null?-1:r.data.limit;
  $('subCurHint').textContent=(CUR==='LKR'?'All amounts are in LKR (Rs).':'All amounts are in USD ($).')+' Sub-resellers: '+(r.data.count||0)+' of '+(lim<0?'unlimited':lim)+'.';
  $('subList').innerHTML=subs.length?subs.map(s=>'<div class="download-item"><div><b>'+safe(s.name)+'</b><div class="muted">Balance '+money(s.coins)+'</div></div></div>').join(''):'<div class="empty">No sub-resellers yet.</div>';
  if(!listsOnly){
  const opts=subs.map(s=>'<option value="'+safe(s.name)+'">'+safe(s.name)+'</option>').join('');
  $('subSendTo').innerHTML=opts;$('subPriceWho').innerHTML=opts;$('lkSub').innerHTML=opts;loadLkPrices();
  $('subPriceItem').innerHTML=items.map(i=>'<option value="'+safe(i.product)+'|'+safe(i.duration)+'" data-cost="'+Number(i.cost)+'">'+safe(i.product)+' · '+safe(i.duration)+' (your cost '+money(i.cost)+')</option>').join('');
  $('subPriceList').innerHTML=sp.length?sp.map(p=>'<div class="download-item"><div><b>'+safe(p.sub)+'</b> · '+safe(p.product)+' · '+safe(p.duration)+'<div class="muted">Sub price '+money(p.amount)+'</div></div><div class="mykeys-actions"><button class="btn" type="button" onclick="editSubPrice(\''+encodeURIComponent(p.sub)+'\',\''+encodeURIComponent(p.product)+'\',\''+encodeURIComponent(p.duration)+'\','+Number(p.amount)+')">Edit</button><button class="btn danger" type="button" onclick="removeSubPrice(\''+encodeURIComponent(p.sub)+'\',\''+encodeURIComponent(p.product)+'\',\''+encodeURIComponent(p.duration)+'\')">Remove</button></div></div>').join(''):'<div class="empty">No sub-reseller prices yet.</div>';
  subPriceFill();
  }
}
function subPriceFill(){
  const o=$('subPriceItem').selectedOptions[0];
  if(o)$('subPriceAmt').value=dispNum(Number(o.dataset.cost));
}
function editSubPrice(encSub,encProd,encDur,amount){
  $('subPriceWho').value=decodeURIComponent(encSub);
  const key=decodeURIComponent(encProd)+'|'+decodeURIComponent(encDur);
  $('subPriceItem').value=key;
  $('subPriceAmt').value=dispNum(amount);
  $('subPriceMsg').textContent='Change the price and press Save price.';
}
async function sendToSub(){
  const amount=fromDisp($('subSendAmt').value);
  if(!(amount>0))return toast('Enter a valid amount.');
  const r=await api('/api/transfer',{to:$('subSendTo').value,amount,note:$('subSendNote').value.trim()});
  toast(r.ok?'Money sent.':(r.data.error||'Transfer failed.'));
  if(r.ok){$('subSendAmt').value='';$('subSendNote').value='';await refresh(true);loadSubs()}
}
async function saveSubPrice(){
  const [product,duration]=($('subPriceItem').value||'|').split('|');
  const r=await api('/api/sub-prices',{sub:$('subPriceWho').value,product,duration,amount:fromDisp($('subPriceAmt').value)});
  $('subPriceMsg').textContent=r.ok?'Price saved.':(r.data.error||'Could not save price.');
  if(r.ok)loadSubs();
}
async function removeSubPrice(encSub,encProd,encDur){
  if(!confirm('Remove this price? The sub-reseller cannot buy this item until a price is set again.'))return;
  const r=await api('/api/sub-prices',{sub:decodeURIComponent(encSub),product:decodeURIComponent(encProd),duration:decodeURIComponent(encDur)},'DELETE');
  toast(r.ok?'Price removed.':(r.data.error||'Could not remove price.'));
  if(r.ok)loadSubs();
}
async function loadAccounts(){
  const r=await api('/api/admin/accounts');
  if(!r.ok){$('acctRows').textContent=r.data.error||'Could not load accounts.';return}
  const rows=r.data.accounts||[];
  $('acctRows').innerHTML=rows.length?rows.map(a=>'<div class="download-item"><div><b>'+safe(a.name)+'</b><div class="muted">'+safe(a.role)+(a.parent?' · under '+safe(a.parent):'')+' · '+a.subs+' sub-reseller(s) · Balance '+money(a.coins)+' · '+ffgEsc(a.email||'no email')+'</div></div><button class="btn" type="button" onclick="showAccount(\''+encodeURIComponent(a.name)+'\')">View</button></div>').join(''):'<div class="empty">No accounts.</div>';
}
async function removeAccount(enc){
  const name=decodeURIComponent(enc);
  if(!confirm('Remove the account "'+name+'"? It cannot log in again. Its past purchases stay in the history.'))return;
  const r=await api('/api/admin/account/delete',{name});
  toast(r.ok?'Account removed.':(r.data.error||'Could not remove the account.'));
  if(r.ok){$('acctDetail').style.display='none';await loadAccounts();await refresh(true)}
}
function toggleAcctHook(){
  const el=$('acctHookText');if(!el)return;
  const showing=el.dataset.shown==='1';
  el.dataset.shown=showing?'0':'1';
  el.textContent=showing?'••••••••':(window.acctHook||'Not set');
}
function toggleAcctPw(){
  const el=$('acctPwText');if(!el)return;
  const showing=el.dataset.shown==='1';
  el.dataset.shown=showing?'0':'1';
  el.textContent=showing?'••••••••':(window.acctPlain||'Not saved. Set a new one below.');
}
async function setAccountPassword(enc){
  const name=decodeURIComponent(enc);
  const r=await api('/api/admin/account/password',{name,password:$('acctNewPw').value});
  toast(r.ok?'Password changed.':(r.data.error||'Could not change the password.'));
  if(r.ok){window.acctPlain=$('acctNewPw').value;$('acctNewPw').value='';const el=$('acctPwText');el.dataset.shown='0';el.textContent='••••••••'}
}
async function saveAccountEdit(enc){
  const name=decodeURIComponent(enc);
  const body={name,newName:$('acctNewName').value.trim(),email:$('acctEmail').value.trim()};
  if($('acctSubLimit'))body.subLimit=Number($('acctSubLimit').value||-1);
  if($('acctTopupLimit'))body.topupLimit=fromDisp($('acctTopupLimit').value||'0');
  if($('acctDlLock'))body.downloadLocked=$('acctDlLock').checked;
  if(document.querySelector('.acctProd'))body.hiddenProducts=[...document.querySelectorAll('.acctProd')].filter(x=>!x.checked).map(x=>x.value);
  const r=await api('/api/admin/account',body);
  toast(r.ok?'Account saved.':(r.data.error||'Could not save account.'));
  if(r.ok){await loadAccounts();await showAccount(encodeURIComponent(r.data.name))}
}
async function showAccount(enc){
  const name=decodeURIComponent(enc);
  const r=await api('/api/admin/accounts?name='+encodeURIComponent(name));
  const box=$('acctDetail');box.style.cssText='display:block;position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);z-index:99998;width:min(560px,94vw);max-height:86vh;overflow:auto;background:#120d1f;color:#f5f3ff;border:1px solid #3b2a66;border-radius:16px;padding:18px;box-shadow:0 20px 60px rgba(0,0,0,.6)';
  if(!r.ok){box.innerHTML='<div class="empty">'+safe(r.data.error||'Could not load account.')+'</div>';return}
  const a=r.data.account,prices=r.data.prices||{},txs=r.data.transactions||[],subs=r.data.subs||[];
  box.innerHTML='<div style="margin:0 0 12px"><button class="btn danger" type="button" onclick="removeAccount(\''+encodeURIComponent(a.name)+'\')">Remove account</button></div><h2>'+safe(a.name)+'</h2>'
    +'<h3>Edit account</h3><div class="field"><label>Username</label><input id="acctNewName" maxlength="30" value="'+safe(a.name)+'"></div><div class="field"><label>Email</label><input id="acctEmail" maxlength="120" value="'+safe(a.email||'')+'"></div>'
    +(a.role==='reseller'||a.role==='subreseller'?'<div class="field"><label>Sub-reseller limit (-1 = unlimited)</label><input id="acctSubLimit" type="number" step="1" min="-1" value="'+Number(a.sub_limit==null?-1:a.sub_limit)+'"></div>':'')
    +(a.role!=='admin'?'<div class="field"><label>Top-up limit total (0 = no limit)</label><input id="acctTopupLimit" type="number" min="0" step="0.01" value="'+dispNum(Number(a.topup_limit||0))+'"><div class="muted">Used so far: '+money(r.data.topup_used||0)+'</div></div><label style="display:flex;gap:8px;align-items:center;margin:8px 0"><input id="acctDlLock" type="checkbox"'+(a.download_locked?' checked':'')+'> Lock downloads for this account</label>':'')
    +(a.role!=='admin'?'<div class="field"><label>Products this account can see (tick only what it should see; with nothing ticked it sees everything)</label>'+[['glory','Glory FF'],['likes','FF Likes'],['keys','Generate keys']].map(([k,t])=>'<label style="display:flex;gap:8px;align-items:center;margin:4px 0"><input type="checkbox" class="acctProd" value="'+k+'"'+((a.hidden_products||[]).includes(k)?'':' checked')+'> '+t+'</label>').join('')+'</div>':'')
    +'<button class="btn primary wide" type="button" onclick="saveAccountEdit(\''+encodeURIComponent(a.name)+'\')">Save changes</button>'
    +'<div class="muted">'+safe(a.role)+(a.parent?' · under '+safe(a.parent):'')+' · Balance '+money(a.coins)+'</div>'
    +'<h3>Sub-resellers</h3>'+(subs.length?subs.map(x=>'<div>'+safe(x)+'</div>').join(''):'<div class="empty">None</div>')
    +'<h3>Prices</h3>'+(Object.keys(prices).length?Object.entries(prices).map(([k,v])=>'<div class="vps-row"><span>'+safe(k)+'</span><b>'+money(v)+'</b></div>').join(''):'<div class="empty">No prices set</div>')
    +'<h3>Transactions</h3>'+(txs.length?txs.map(t=>'<div class="ffg-log"><b>'+safe(t.kind)+'</b> · '+money(t.amount)+(t.counterparty?' · '+safe(t.counterparty):'')+'<div class="muted">'+safe(t.time)+' · admin share '+money(t.admin_share||0)+' · margin '+money(t.margin||0)+(t.note?' · '+safe(t.note):'')+'</div></div>').join(''):'<div class="empty">No transactions</div>');
  box.insertAdjacentHTML('afterbegin','<div style="text-align:right;margin-bottom:8px"><button class="btn" type="button" onclick="$(\'acctDetail\').style.display=\'none\'">✕ Close</button></div>');
  if(a.role!=='admin'){
    box.insertAdjacentHTML('beforeend','<div class="panel" style="margin-top:14px"><h3>Password</h3><div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span id="acctPwText" style="font-family:monospace">••••••••</span><button class="btn" type="button" onclick="toggleAcctPw()">Show</button></div><div class="field" style="margin-top:10px"><label>New password (6-64 characters)</label><input id="acctNewPw" type="text" autocomplete="off"></div><button class="btn primary wide" type="button" onclick="setAccountPassword(\''+encodeURIComponent(a.name)+'\')">Change password</button></div>');
    window.acctPlain=a.plain||'';
    window.acctHook=a.webhook||'';
    box.insertAdjacentHTML('beforeend','<div class="panel" style="margin-top:14px"><h3>Discord webhook</h3><div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span id="acctHookText" style="font-family:monospace;word-break:break-all">'+(window.acctHook?'••••••••':'Not set')+'</span>'+(window.acctHook?'<button class="btn" type="button" onclick="toggleAcctHook()">Show</button>':'')+'</div></div>');
  }
}
let lastTypeAt=0,lastStateKey='';
document.addEventListener('input',()=>{lastTypeAt=Date.now()},true);
document.addEventListener('change',()=>{lastTypeAt=Date.now()},true);
function userBusy(){
  const a=document.activeElement;
  if(a&&['INPUT','SELECT','TEXTAREA'].includes(a.tagName))return true;
  return Date.now()-lastTypeAt<8000;
}
function refreshPageLists(p){
  if(p==='gloryshop')loadGloryOrders();
  if(p==='subres')loadSubs(true);
  if(p==='accounts')loadAccounts();
  if(p==='likes')loadLikes(true);
  if(p==='likesadmin')loadLikesAdmin(true);
  if(p==='feed')loadFeed();
}
setInterval(async()=>{
  if(document.hidden||!current||!token||userBusy())return;
  const r=await api('/api/state');
  if(!r.ok)return;
  const key=JSON.stringify(r.data);
  const pg=document.querySelector('.page.active')?.id;
  const formPages=['apiprices','accounts','profile','subres','likes','likesadmin','feed'];
  if(key!==lastStateKey&&!formPages.includes(pg)){lastStateKey=key;await refresh(true)}
  refreshPageLists(pg);
  if(token&&current)loadNotes();
  syncFloating();
  applyProductAccess();
  checkEmailGate();
},10000);
let apGloryRows=[];
async function loadApiPrices(){
  const [lk,gl]=await Promise.all([api('/api/admin/likes'),api('/api/ffglory/store/admin')]);
  const L=[['price_100','100 likes (one time)'],['price_200','200 likes (one time)']];
  if(!lk.ok){$('apLikes').textContent=lk.data.error||'Could not load likes prices.'}
  else{
    $('apLikes').innerHTML='<table class="kv-table"><tr><th>Item</th><th>Customer</th><th>Reseller</th><th>Sub-reseller</th><th></th></tr>'
      +L.map(([item,label])=>'<tr><td>'+ffgEsc(label)+'</td>'
        +['customer','reseller','subreseller'].map(rk=>'<td><input id="ap_l_'+item+'_'+rk+'" type="number" min="0" step="0.01" value="'+dispNum(Number(lk.data.prices[rk][item]||0))+'" style="width:90px"></td>').join('')
        +'<td><button class="btn primary" type="button" onclick="saveApLikes(\''+item+'\')">Save</button></td></tr>').join('')+'</table>';
  }
  const D=lk.ok?(lk.data.sub_durations||[]):[];
  window.apDurRows=D;
  $('apDur').innerHTML=D.length?'<table class="kv-table"><tr><th>Days</th><th>Likes per day</th><th>Customer</th><th>Reseller</th><th></th></tr>'
    +D.map((d,i)=>'<tr><td>'+d.days+'</td><td>'+d.pack+'</td>'+['customer','reseller'].map(rk=>'<td><input id="ap_d_'+i+'_'+rk+'" type="number" min="0" step="0.01" value="'+dispNum(Number(d[rk]||0))+'" style="width:90px"></td>').join('')
    +'<td><button class="btn primary" type="button" onclick="saveApDuration('+i+')">Save</button> <button class="btn danger" type="button" onclick="removeApDuration('+d.days+',\''+d.pack+'\')">Remove</button></td></tr>').join('')+'</table>'
    :'<div class="empty">No subscription lengths yet. Add one below.</div>';
  if(!gl.ok){$('apGlory').textContent=gl.data.error||'Could not load Glory regions.';apGloryRows=[]}
  else{
    apGloryRows=gl.data.regions||[];
    $('apGlory').innerHTML=apGloryRows.length?'<table class="kv-table"><tr><th>Region</th><th>Tier</th><th>Reseller</th><th>Customer</th><th></th></tr>'
      +apGloryRows.map((r,i)=>'<tr><td>'+ffgEsc(r.region_name)+'</td><td>'+ffgEsc(r.tier)+'</td>'
        +'<td><input id="ap_g_'+i+'_reseller" type="number" min="0" step="0.01" value="'+dispNum(Number(r.price_rs||0))+'" style="width:90px"></td>'
        +'<td><input id="ap_g_'+i+'_customer" type="number" min="0" step="0.01" value="'+dispNum(Number(r.customer_price_rs||0))+'" style="width:90px"></td>'
        +'<td><button class="btn primary" type="button" onclick="saveApGlory('+i+')">Save</button></td></tr>').join('')+'</table>'
      :'<div class="empty">No Glory regions.</div>';
  }
}
async function saveApLikes(item){
  const prices={};
  ['customer','reseller','subreseller'].forEach(rk=>{prices[rk]=fromDisp($('ap_l_'+item+'_'+rk).value||'0')});
  const r=await api('/api/admin/api-prices/likes',{item,prices});
  toast(r.ok?'Likes price saved.':(r.data.error||'Could not save.'));
}
async function saveApDuration(i){
  const d=window.apDurRows[i];
  const r=await api('/api/admin/api-prices/sub-duration',{days:d.days,pack:d.pack,prices:{customer:fromDisp($('ap_d_'+i+'_customer').value||'0'),reseller:fromDisp($('ap_d_'+i+'_reseller').value||'0')}});
  toast(r.ok?'Price saved.':(r.data.error||'Could not save.'));
  if(r.ok)loadApiPrices();
}
async function removeApDuration(days,pack){
  if(!confirm('Remove the '+days+'-day subscription at '+pack+' likes per day?'))return;
  const r=await api('/api/admin/api-prices/sub-duration/remove',{days,pack});
  toast(r.ok?'Removed.':(r.data.error||'Could not remove.'));
  if(r.ok)loadApiPrices();
}
async function addApDuration(){
  const days=Number($('apDurNew').value),pack=$('apDurPack').value;
  if(!days||days<2||days>365)return toast('Enter a number of days from 2 to 365.');
  const r=await api('/api/admin/api-prices/sub-duration',{days,pack,prices:{customer:fromDisp($('apDurCust').value||'0'),reseller:fromDisp($('apDurRes').value||'0')}});
  toast(r.ok?'Length added.':(r.data.error||'Could not add.'));
  if(r.ok){$('apDurNew').value='';$('apDurCust').value='';$('apDurRes').value='';loadApiPrices()}
}
async function saveApGlory(i){
  const row=apGloryRows[i];
  if(!row)return toast('Reload the page and try again.');
  const r=await api('/api/admin/api-prices/glory',{region_id:row.id,price_rs:fromDisp($('ap_g_'+i+'_reseller').value||'0'),customer_price_rs:fromDisp($('ap_g_'+i+'_customer').value||'0')});
  toast(r.ok?'Glory price saved.':(r.data.error||'Could not save.'));
}
async function loadLkPrices(){
  const sub=$('lkSub').value,box=$('lkRows');
  if(!sub){box.textContent='Add a sub-reseller first.';return}
  const r=await api('/api/my/likes-prices?sub='+encodeURIComponent(sub));
  if(!r.ok){box.textContent=r.data.error||'Could not load prices.';return}
  box.innerHTML=r.data.rows.length?'<table class="kv-table"><tr><th>Item</th><th>Your cost</th><th>Like subseller price</th><th></th></tr>'
    +r.data.rows.map((x,i)=>'<tr><td>'+ffgEsc(x.label)+'</td><td>'+money(x.cost)+'</td><td><input id="lk_'+i+'" type="number" min="0" step="0.01" value="'+dispNum(Number(x.amount!==null?x.amount:x.cost))+'" style="width:100px"></td><td><button class="btn primary" type="button" onclick="saveLkPrice(\''+encodeURIComponent(sub)+'\','+x.days+',\''+x.pack+'\','+i+')">Save</button></td></tr>').join('')+'</table>'
    :'<div class="empty">No likes prices are set by the admin yet.</div>';
}
async function saveLkPrice(encSub,days,pack,i){
  const r=await api('/api/my/likes-prices',{sub:decodeURIComponent(encSub),days,pack,amount:fromDisp($('lk_'+i).value||'0')});
  toast(r.ok?'Price saved.':(r.data.error||'Could not save.'));
  if(r.ok)loadLkPrices();
}
async function loadIndivAccounts(){
  const r=await api('/api/admin/accounts');
  if(!r.ok)return;
  $('indivAcct').innerHTML=(r.data.accounts||[]).filter(a=>a.role!=='admin').map(a=>'<option value="'+ffgEsc(a.name)+'">'+ffgEsc(a.name)+' ('+ffgEsc(a.role)+')</option>').join('');
}
async function loadIndiv(){
  const name=$('indivAcct').value,box=$('indivRows');
  if(!name){box.textContent='Choose an account.';return}
  const r=await api('/api/admin/individual-prices?name='+encodeURIComponent(name));
  if(!r.ok){box.textContent=r.data.error||'Could not load.';return}
  window.indivRows=r.data.rows;
  box.innerHTML='<table class="kv-table"><tr><th>Item</th><th>Normal price</th><th>Price for this account</th><th></th></tr>'
    +r.data.rows.map((x,i)=>'<tr><td>'+ffgEsc(x.label)+'</td><td>'+money(x.default)+'</td><td><input id="ind_'+i+'" type="number" min="0" step="0.01" placeholder="normal" value="'+(x.value!==null?dispNum(Number(x.value)):'')+'" style="width:110px"></td><td><button class="btn primary" type="button" onclick="saveIndiv('+i+')">Save</button></td></tr>').join('')+'</table>';
}
async function saveIndiv(i){
  const x=window.indivRows[i],raw=$('ind_'+i).value.trim();
  const r=await api('/api/admin/individual-prices',{name:$('indivAcct').value,kind:x.kind,key:x.key,amount:raw===''?null:fromDisp(raw)});
  toast(r.ok?(raw===''?'Back to the normal price.':'Price saved for this account.'):(r.data.error||'Could not save.'));
  if(r.ok)loadIndiv();
}
async function copyLikesText(id){
  const r=await api('/api/likes/order/'+encodeURIComponent(id));
  if(!r.ok)return toast(r.data.error||'Could not load the order.');
  const o=r.data.order,v=x=>(x===null||x===undefined||x==='')?'-':String(x);
  const lines=o.kind==='subscribe'
    ?['📅 Likes subscription started','Nickname: '+v(o.nickname),'UID: '+v(o.uid),'Likes per day: '+v(o.pack),'Days: '+v(o.days),'Ends: '+v(o.end_at),'Order: '+v(o.id)]
    :['✅ Likes sent','Nickname: '+v(o.nickname),'UID: '+v(o.uid),'Likes given: '+v(o.likes_given),'Before: '+v(o.likes_before),'After: '+v(o.likes_after),'Order: '+v(o.id)];
  const text=lines.join('\n');
  try{await navigator.clipboard.writeText(text)}catch(e){
    const t=document.createElement('textarea');t.value=text;document.body.appendChild(t);t.select();document.execCommand('copy');t.remove();
  }
  toast('Copied to clipboard.');
}
function ntPick(){
  $('ntAcctWrap').style.display=$('ntTarget').value==='account'?'':'none';
}
async function loadNtAccounts(){
  const r=await api('/api/admin/accounts');
  if(!r.ok)return;
  $('ntAcct').innerHTML=(r.data.accounts||[]).filter(a=>a.role!=='admin').map(a=>'<option value="'+ffgEsc(a.name)+'">'+ffgEsc(a.name)+' ('+ffgEsc(a.role)+')</option>').join('');
}
async function sendNotice(){
  const body={target:$('ntTarget').value,title:$('ntTitle').value.trim(),body:$('ntBody').value.trim()};
  if(body.target==='account')body.name=$('ntAcct').value;
  const r=await api('/api/admin/notify',body);
  $('ntMsg').textContent=r.ok?('Sent to '+r.data.sent+'.'):(r.data.error||'Could not send.');
  if(r.ok){$('ntTitle').value='';$('ntBody').value=''}
}
async function saveLogo(){
  const f=$('logoFile').files[0];
  if(!f)return $('logoMsg').textContent='Choose an image first.';
  const dataUrl=await new Promise((res,rej)=>{const fr=new FileReader();fr.onload=()=>res(fr.result);fr.onerror=rej;fr.readAsDataURL(f)});
  const r=await api('/api/admin/logo',{image:dataUrl});
  $('logoMsg').textContent=r.ok?'Logo saved. It shows the next time someone installs the app.':(r.data.error||'Could not save the logo.');
}
async function clearLogo(){
  const r=await api('/api/admin/logo',{image:''});
  $('logoMsg').textContent=r.ok?'Back to the default icon.':(r.data.error||'Could not change the logo.');
}
async function downloadExport(scope){
  const resp=await fetch('/api/admin/export?scope='+encodeURIComponent(scope),{headers:{'X-Token':token}});
  if(!resp.ok){let j={};try{j=await resp.json()}catch(e){}return toast(j.error||'Could not download.')}
  const url=URL.createObjectURL(await resp.blob());
  const a=document.createElement('a');a.href=url;a.download='members-'+scope+'.csv';document.body.appendChild(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),4000);
}
function showEmailGate(){
  if(document.getElementById('emailGate'))return;
  const g=document.createElement('div');g.id='emailGate';
  g.style.cssText='position:fixed;inset:0;z-index:99999;background:rgba(5,3,12,.85);display:flex;align-items:center;justify-content:center;padding:16px';
  g.innerHTML='<div style="background:#120d1f;color:#f5f3ff;border:1px solid #3b2a66;border-radius:16px;padding:24px;max-width:420px;width:100%"><h2 style="margin:0 0 8px">Add your email</h2><div class="muted" style="margin-bottom:14px">Your email is needed for your account. You only add it once.</div><input id="gateEmail" type="email" placeholder="you@example.com" style="width:100%;padding:12px;border-radius:10px;border:1px solid #3b2a66;background:#0b0714;color:#fff"><button id="gateSave" type="button" style="margin-top:14px;width:100%;padding:12px;border:0;border-radius:10px;background:#7c3aed;color:#fff;font-weight:700;cursor:pointer">Save email</button><div id="gateMsg" class="muted" style="margin-top:10px"></div></div>';
  document.body.appendChild(g);
  $('gateSave').onclick=async()=>{
    const email=$('gateEmail').value.trim();
    const r=await api('/api/profile',{newName:S.name,email});
    if(!r.ok){$('gateMsg').textContent=r.data.error||'Could not save.';return}
    g.remove();toast('Email saved.');await refresh(true);
  };
}
function checkEmailGate(){
  if(!S||!current)return;
  if(S.role!=='admin'&&!S.email)showEmailGate();
  else{const g=document.getElementById('emailGate');if(g)g.remove()}
}
async function loadApSubAccounts(){
  const r=await api('/api/admin/accounts');
  if(!r.ok)return;
  $('apSub').innerHTML=(r.data.accounts||[]).filter(a=>a.role==='subreseller').map(a=>'<option value="'+ffgEsc(a.name)+'">'+ffgEsc(a.name)+'</option>').join('')||'<option value="">No sub-resellers yet</option>';
}
async function loadApSub(){
  const sub=$('apSub').value,box=$('apSubRows');
  if(!sub){box.textContent='No sub-reseller to show.';return}
  const r=await api('/api/admin/sub-likes?sub='+encodeURIComponent(sub));
  if(!r.ok){box.textContent=r.data.error||'Could not load.';return}
  window.apSubRows=r.data.rows;
  box.innerHTML=r.data.rows.length?'<table class="kv-table"><tr><th>Item</th><th>Reseller cost</th><th>Sub-reseller price</th><th></th></tr>'
    +r.data.rows.map((x,i)=>'<tr><td>'+ffgEsc(x.label)+'</td><td>'+money(x.cost)+'</td><td><input id="aps_'+i+'" type="number" min="0" step="0.01" placeholder="not set" value="'+(x.amount!==null?dispNum(Number(x.amount)):'')+'" style="width:100px"></td><td><button class="btn primary" type="button" onclick="saveApSub('+i+')">Save</button></td></tr>').join('')+'</table>'
    :'<div class="empty">No likes prices are set by the admin yet.</div>';
}
async function saveApSub(i){
  const x=window.apSubRows[i],raw=$('aps_'+i).value.trim();
  if(raw===''){toast('Type a price first.');return}
  const r=await api('/api/admin/sub-likes',{sub:$('apSub').value,days:x.days,pack:x.pack,amount:fromDisp(raw)});
  toast(r.ok?'Sub-reseller price saved.':(r.data.error||'Could not save.'));
  if(r.ok)loadApSub();
}
async function loadFeed(){
  const r=await api('/api/admin/feed');
  if(!r.ok){$('feedRows').textContent=r.data.error||'Could not load the feed.';return}
  const rows=r.data.items||[];
  $('feedRows').innerHTML=rows.length?rows.map(x=>'<div class="download-item"><div><b>'+ffgEsc(x.type)+'</b> · '+ffgEsc(x.target)+'<div class="muted">'+ffgEsc(x.time)+' · Seller: '+ffgEsc(x.user)+(x.role?' ('+ffgEsc(x.role)+')':'')+'</div><div class="muted">'+ffgEsc(x.detail)+'</div><div class="muted">Order ID '+ffgEsc(x.id)+' · '+ffgEsc(x.status)+' · '+money(x.amount)+'</div></div></div>').join(''):'<div class="empty">No purchases yet.</div>';
}
let likesCooldownUntil=0,likesCooldownTimer=null;
function likesCoolingDown(){return Date.now()<likesCooldownUntil}
function likesApplyLock(){
  const left=Math.max(0,Math.ceil((likesCooldownUntil-Date.now())/1000));
  document.querySelectorAll('[data-likes-action]').forEach(b=>{
    if(left>0){
      if(!b.dataset.oldText)b.dataset.oldText=b.textContent;
      b.disabled=true;b.textContent='Wait '+left+'s';
    }else if(b.dataset.oldText){
      b.disabled=false;b.textContent=b.dataset.oldText;delete b.dataset.oldText;
    }
  });
  if(left<=0&&likesCooldownTimer){clearInterval(likesCooldownTimer);likesCooldownTimer=null}
}
function likesStartCooldown(sec){
  likesCooldownUntil=Date.now()+sec*1000;
  likesApplyLock();
  if(!likesCooldownTimer)likesCooldownTimer=setInterval(likesApplyLock,250);
}
async function likesDone(msg){
  toast(msg);
  await refresh(true);
  await loadLikes();
}
async function downloadLikesReceipt(id){
  const resp=await fetch('/api/likes/receipt/'+encodeURIComponent(id)+'/pdf',{headers:{'X-Token':token}});
  if(!resp.ok){let j={};try{j=await resp.json()}catch(e){}return toast(j.error||'Could not make the receipt.')}
  const url=URL.createObjectURL(await resp.blob());
  const a=document.createElement('a');a.href=url;a.download='receipt-'+id+'.pdf';document.body.appendChild(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),4000);
}
let likesMeta=null;
function likesNextDelivery(){
  const now=new Date();
  const t=new Date(Date.UTC(now.getUTCFullYear(),now.getUTCMonth(),now.getUTCDate(),22,0,0));
  if(t<=now)t.setUTCDate(t.getUTCDate()+1);
  return t;
}
function likesRenderOptions(){
  if(!likesMeta)return;
  const pack=$('likePack').value||'100',dsel=$('likeDays'),keep=dsel.value||'1';
  const opts=['<option value="1">1 day · one-time · '+money(likesMeta.prices[pack])+'</option>'].concat((likesMeta.sub_durations||[]).filter(d=>d.pack===pack).map(d=>'<option value="'+d.days+'">'+d.days+' days · '+pack+' likes per day · '+money(d.price)+'</option>'));
  dsel.innerHTML=opts.join('');
  dsel.value=keep;
}
function likesUpdateSummary(){
  if(!likesMeta)return;
  likesRenderOptions();
  const pack=$('likePack').value||'100',days=Number($('likeDays').value||1);
  let txt;
  if(days===1){
    txt='One-time: '+pack+' likes are sent now. You pay '+money(likesMeta.prices[pack])+'.';
  }else{
    const pk=$('likePack').value||'100';
    const total=((likesMeta.sub_durations||[]).find(d=>d.days===days&&d.pack===pk)||{}).price||0;
    const ends=new Date(Date.now()+days*864e5).toLocaleDateString();
    txt='Subscription: '+pack+' likes every day for '+days+' days. You pay '+money(total)+' now. If the UID has not had likes today, the first delivery is sent right away. After that, every day at 04:00 BD time (next: '+likesNextDelivery().toLocaleString()+'). Ends about '+ends+'.';
  }
  $('likeSummary').textContent=txt;
}
async function loadLikeMeta(){
  const m=await api('/api/likes/meta');
  if(!m.ok)return;
  likesMeta=m.data;
  const pk=$('likePack'),pprev=pk.value||'100';
  pk.innerHTML='<option value="100">100 likes</option><option value="200">200 likes</option>';
  pk.value=pprev;
  likesUpdateSummary();
}
async function likesCheckId(){
  const uid=$('likeUid').value.trim(),box=$('likeCheck');
  box.style.display='';
  const r=await api('/api/likes/check-id?uid='+encodeURIComponent(uid));
  if(!r.ok){box.textContent=r.data.error||'Could not check this ID.';return}
  const i=r.data.info||{};
  const can=i.eligible_now?'Yes, likes can be sent now.':('Not yet. Eligible again at '+(i.eligible_at||'—')+' (about '+(i.hours_until_eligible||0)+' hours).');
  box.innerHTML='<b>'+ffgEsc(i.name||i.player_name||'Player')+'</b> · UID '+ffgEsc(i.uid||uid)+'<br>Current likes: '+ffgEsc(i.current_likes)+'<br>Can receive likes now: '+ffgEsc(can)+'<br>Likes in the last 24 hours: '+ffgEsc(i.likes_delivered_last_24h)+' · Capacity left: '+ffgEsc(i.remaining_likes_capacity)+(i.last_received_at?'<br>Last received: '+ffgEsc(i.last_received_at):'');
}
async function likesHistory(){
  const uid=$('histUid').value.trim()||$('likeUid').value.trim(),out=$('histOut');
  const r=await api('/api/likes/uid-stats?uid='+encodeURIComponent(uid)+'&days='+encodeURIComponent($('histDays').value));
  if(!r.ok){out.textContent=r.data.error||'Could not load history.';return}
  const st=r.data.stats||{},rows=(st.daily||[]).map(d=>'<tr><td>'+ffgEsc(d.date)+'</td><td>'+ffgEsc(d.likes)+'</td><td>'+ffgEsc(d.requests)+'</td><td>'+ffgEsc(d.subscription_likes)+'</td><td>'+ffgEsc(d.manual_likes)+'</td></tr>').join(''),sub=st.subscription;
  out.innerHTML='<div class="notice">Total likes: '+ffgEsc(st.total_likes)+' over '+ffgEsc(st.days)+' days</div>'
    +(rows?'<table class="kv-table"><tr><th>Date</th><th>Likes</th><th>Requests</th><th>Subscription</th><th>Manual</th></tr>'+rows+'</table>':'<div class="empty">No likes in this period.</div>')
    +(sub?'<div class="notice">Subscription: '+ffgEsc(sub.status_label)+' · '+ffgEsc(sub.likes_per_day)+' per day · sent '+ffgEsc(sub.days_sent)+' of '+ffgEsc(sub.total_days)+' · remaining '+ffgEsc(sub.days_remaining)+' · next '+ffgEsc(sub.next_send_at)+'</div>':'');
}
async function likesSubmitInner(){
  const uid=$('likeUid').value.trim(),pack=$('likePack').value,days=Number($('likeDays').value||1);
  if(days===1){
    const r=await api('/api/likes/buy',{uid,pack});
    if(r.ok){$('likeMsg').textContent='Likes sent. Before '+r.data.likes_before+', after '+r.data.likes_after+'. Order '+r.data.order_id;showLikesDone({name:r.data.nickname||S.name,uid:uid,total:Number(pack)+' Likes'});return likesDone('Likes sent.')}
    $('likeMsg').textContent=r.data.error||'Could not send likes.';
    return;
  }
  const r=await api('/api/likes/subscribe',{uid,pack,days});
  if(r.ok){$('likeMsg').textContent='Subscription started. Order '+r.data.order_id;showLikesDone({name:S.name,uid:uid,total:(r.data.total_likes||0)+' Likes',sub:days+' days × '+pack+' likes per day'});return likesDone('Subscription started.')}
  $('likeMsg').textContent=r.data.error||'Could not subscribe.';
}
async function likesSubmit(){
  const btn=$('likeBuyBtn');
  if(btn&&btn.disabled)return;
  if(btn){btn.disabled=true;btn.dataset.label=btn.textContent;btn.textContent='Processing…'}
  try{await likesSubmitInner()}
  finally{if(btn){btn.disabled=false;btn.textContent=btn.dataset.label||'Buy likes'}}
}
async function likesCancel(uid){
  if(likesCoolingDown())return;
  if(!confirm('Cancel this subscription? Days already paid are not refunded.'))return;
  likesStartCooldown(10);
  const r=await api('/api/likes/cancel',{uid});
  if(r.ok)return likesDone('Subscription cancelled.');
  toast(r.data.error||'Could not cancel.');
}
async function loadLikes(listsOnly){
  const pSubs=api('/api/likes/subscriptions'),pOrders=api('/api/likes/orders');
  if(!listsOnly)await loadLikeMeta();
  const subs=await pSubs;
  const items=subs.ok?(subs.data.subscriptions||[]):[];
  const nx=likesNextDelivery().toLocaleString();
  $('likeSubs').innerHTML=items.length?items.map(it=>{
    const o=it.order,left=it.days_left,sent=it.likes_delivered;
    const enc=encodeURIComponent(o.uid);
    return '<div class="download-item" style="display:block">'
      +'<div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px"><div><b>'+ffgEsc(o.user)+'</b> · Subscription · UID '+ffgEsc(o.uid)+'</div><b>'+ffgEsc(o.status)+'</b></div>'
      +'<table class="kv-table">'
      +'<tr><td>Product</td><td>'+ffgEsc(o.pack)+' likes per day · '+ffgEsc(o.days)+' days</td></tr>'
      +'<tr><td>Days left</td><td>'+(left===null||left===undefined?'—':ffgEsc(left))+'</td></tr>'
      +'<tr><td>Likes per day</td><td>'+ffgEsc(o.pack)+'</td></tr>'
      +'<tr><td>Likes delivered</td><td>'+(sent===null||sent===undefined?'—':ffgEsc(sent))+' of '+ffgEsc(Number(o.pack)*Number(o.days))+'</td></tr>'
      +'<tr><td>Ends</td><td>'+ffgEsc(o.end_at||'—')+'</td></tr>'
      +'<tr><td>Next delivery</td><td>'+ffgEsc(nx)+' (04:00 BD)</td></tr>'
      +'</table>'
      +'<div class="mykeys-actions"><button class="btn" type="button" onclick="copyLikesText(\''+ffgEsc(o.id)+'\')">Copy text</button><button class="btn" type="button" onclick="openLikesDetails(\''+ffgEsc(o.id)+'\')">Details</button><button class="btn" type="button" onclick="openLikesInvoice(\''+ffgEsc(o.id)+'\')">Invoice</button><button class="btn" type="button" onclick="downloadLikesReceipt(\''+ffgEsc(o.id)+'\')">Receipt PDF</button><button data-likes-action class="btn danger" type="button" onclick="likesCancel(decodeURIComponent(\''+enc+'\'))">Cancel subscription</button></div></div>';
  }).join(''):'<div class="empty">No active subscriptions.</div>';
  const r=await pOrders;
  if(!r.ok){$('likeOrders').textContent=r.data.error||'Could not load orders.';return}
  const rows=r.data.orders||[];
  $('likeOrders').innerHTML=rows.length?rows.map(o=>{
    const product=o.kind==='subscribe'?('Subscription · '+o.pack+' likes per day · '+o.days+' days'):(o.pack+' likes · one-time');
    return '<div class="download-item" style="display:block">'
      +'<div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px"><div><b>'+ffgEsc(o.user)+'</b> · '+ffgEsc(product)+'</div><b>'+ffgEsc(o.status)+'</b></div>'
      +'<div class="muted">Order ID '+ffgEsc(o.id)+' · UID '+ffgEsc(o.uid)+' · '+ffgEsc(o.created)+'</div>'
      +'<div class="mykeys-actions"><button class="btn" type="button" onclick="copyLikesText(\''+ffgEsc(o.id)+'\')">Copy text</button><button class="btn" type="button" onclick="openLikesDetails(\''+ffgEsc(o.id)+'\')">Details</button><button class="btn" type="button" onclick="openLikesInvoice(\''+ffgEsc(o.id)+'\')">Invoice</button><button class="btn" type="button" onclick="downloadLikesReceipt(\''+ffgEsc(o.id)+'\')">Receipt PDF</button></div></div>';
  }).join(''):'<div class="empty">No orders yet.</div>';
}
async function loadLikesAdmin(listsOnly){
  if(!$('likesDay').value)$('likesDay').value=new Date().toLocaleDateString('en-CA');
  const r=await api('/api/admin/likes?day='+encodeURIComponent($('likesDay').value));
  if(!r.ok){$('likesTotals').textContent=r.data.error||'Could not load the report.';return}
  const d=r.data,usage=d.api_status&&d.api_status.usage?d.api_status.usage:null;
  $('likesKpis').innerHTML=[
    ['Like orders today',d.totals.orders],['Likes given today',d.totals.likes_given],['Charged today',money(d.totals.charged)],
    ['Active subscriptions',d.active_count],['API used today',usage&&usage.used_today!=null?usage.used_today:'—'],['API remaining today',usage&&usage.remaining_today!=null?usage.remaining_today:'—']
  ].map(([k,v])=>'<div class="kpi-card"><div class="muted">'+ffgEsc(k)+'</div><b>'+ffgEsc(String(v))+'</b></div>').join('');
  $('likesTotals').textContent='Day '+d.day;
  $('likesAdminOrders').innerHTML=d.orders.length?d.orders.map(o=>'<div class="download-item"><div><b>'+ffgEsc(o.id)+'</b><div class="muted">'+ffgEsc(o.created)+' · '+ffgEsc(o.user)+' ('+ffgEsc(o.seller_role)+') · UID '+ffgEsc(o.uid)+' '+ffgEsc(o.nickname||'')+'</div><div class="muted">'+(o.kind==='subscribe'?'Subscription '+ffgEsc(o.pack)+'/day x '+ffgEsc(o.days)+' days · '+ffgEsc(o.status):ffgEsc(o.pack)+' likes · before '+ffgEsc(o.likes_before)+' · after '+ffgEsc(o.likes_after)+' · given '+ffgEsc(o.likes_given))+' · server '+ffgEsc(o.server)+'</div></div><div class="mykeys-actions"><button class="btn" type="button" onclick="openLikesInvoice(\''+ffgEsc(o.id)+'\')">Invoice</button><button class="btn" type="button" onclick="downloadLikesReceipt(\''+ffgEsc(o.id)+'\')">Receipt PDF</button></div></div>').join(''):'<div class="empty">No orders on this day.</div>';
  $('likesAdminSubs').innerHTML=d.active_subscriptions.length?d.active_subscriptions.map(o=>'<div class="download-item"><div><b>UID '+ffgEsc(o.uid)+'</b><div class="muted">'+ffgEsc(o.user)+' · '+ffgEsc(o.pack)+'/day · '+ffgEsc(o.days)+' days · since '+ffgEsc(o.created)+' · '+ffgEsc(o.server)+'</div></div><button class="btn danger" type="button" onclick="likesCancel(\''+ffgEsc(o.uid)+'\')">Cancel</button></div>').join(''):'<div class="empty">No active subscriptions.</div>';
  const st=d.api_status||{},acc=st.account||{},us=st.usage||{},bill=st.billing||{},due=(st.monthly_billing||[]).filter(x=>x.payment_status==='due');
  $('likesApiInfo').textContent=d.api_status_error?('Account: '+d.api_status_error)
    :('Account: '+(acc.name||'-')+' · '+(acc.user_type||'-')+(us.prepaid_balance_display?' · Balance '+us.prepaid_balance_display:'')+(bill.rate_per_group_use!=null?' · Rate per use '+bill.rate_per_group_use:'')+(due.length?' · Due: '+due.map(x=>x.month_label+' '+x.amount).join(', '):''))
    +'\nMembers: '+(d.api_members_error?d.api_members_error:JSON.stringify(d.api_members||{}));
  if(!listsOnly){
  const rolesNames=[['customer','Customers'],['reseller','Resellers'],['subreseller','Sub-resellers']];
  const cell=(rk,f)=>'<td><input id="lp_'+rk+'_'+f+'" type="number" min="0" step="0.01" value="'+dispNum(d.prices[rk][f])+'" style="width:90px"></td>';
  $('lpTable').innerHTML='<table class="kv-table"><tr><th>Role</th><th>100 likes</th><th>200 likes</th><th>Per day, 100</th><th>Per day, 200</th></tr>'
    +rolesNames.map(([rk,label])=>'<tr><td>'+label+'</td>'+cell(rk,'price_100')+cell(rk,'price_200')+cell(rk,'sub_price_100')+cell(rk,'sub_price_200')+'</tr>').join('')+'</table>';
  }
}
async function saveLikesPrices(){
  const roles={};
  ['customer','reseller','subreseller'].forEach(rk=>{roles[rk]={};['price_100','price_200','sub_price_100','sub_price_200'].forEach(f=>{roles[rk][f]=fromDisp($('lp_'+rk+'_'+f).value||'0')})});
  const r=await api('/api/admin/likes/prices',{roles});
  $('lpMsg').textContent=r.ok?'Prices saved.':(r.data.error||'Could not save.');
}
async function likesSearchId(inputId,outId){
  const id=($(inputId).value||'').trim().toUpperCase(),out=$(outId);
  if(!id){out.textContent='Type an order ID.';return}
  const r=await api('/api/likes/order/'+encodeURIComponent(id));
  if(!r.ok){out.innerHTML='<div class="empty">'+ffgEsc(r.data.error||'Order not found.')+'</div>';return}
  const o=r.data.order,v=x=>(x===null||x===undefined||x==='')?'—':ffgEsc(String(x));
  out.innerHTML='<div class="download-item"><div><b>'+v(o.nickname||'Player')+'</b> · UID '+v(o.uid)+'<div class="muted">Order ID '+v(o.id)+' · '+v(o.created)+'</div>'+(o.kind==='subscribe'?'':'<div class="muted">Before '+v(o.likes_before)+' · After '+v(o.likes_after)+'</div>')+'</div><div class="mykeys-actions"><button class="btn" type="button" onclick="openLikesDetails(\''+ffgEsc(o.id)+'\')">Details</button><button class="btn" type="button" onclick="openLikesInvoice(\''+ffgEsc(o.id)+'\')">Invoice</button><button class="btn primary" type="button" onclick="downloadLikesReceipt(\''+ffgEsc(o.id)+'\')">Receipt PDF</button></div></div>';
}
async function openLikesDetails(id){
  const win=window.open('','_blank');
  const r=await api('/api/likes/order/'+encodeURIComponent(id));
  if(!r.ok){if(win)win.close();return toast(r.data.error||'Could not load the details.')}
  const o=r.data.order,raw=o.raw;
  const rows=Object.entries(o).filter(([k])=>k!=='raw').map(([k,v])=>'<tr><td>'+ffgEsc(k.replace(/_/g,' '))+'</td><td>'+(v===null||v===undefined||v===''?'—':ffgEsc(String(v)))+'</td></tr>').join('');
  const html='<!doctype html><html><head><meta charset="utf-8"><title>Order '+ffgEsc(o.id)+'</title><style>body{font-family:Segoe UI,Arial,sans-serif;background:#f4f1fb;margin:0;padding:24px;color:#1f1733}.card{max-width:860px;margin:0 auto;background:#fff;border-radius:16px;padding:24px;box-shadow:0 10px 40px rgba(60,20,120,.15)}h1{margin:0 0 6px;font-size:22px;color:#4c1d95}code{font-family:Consolas,Menlo,monospace;font-weight:800}table{width:100%;border-collapse:collapse;margin-top:14px}td{padding:9px 6px;border-bottom:1px solid #ece8f7;font-size:14px;word-break:break-word}td:first-child{color:#6b5b95;width:34%;text-transform:capitalize}pre{background:#f5f3ff;padding:14px;border-radius:12px;overflow:auto;font-size:12px}</style></head><body><div class="card"><h1>Order details</h1><div>ID: <code>'+ffgEsc(o.id)+'</code></div><table>'+rows+'</table><h3>Full API response</h3><pre>'+ffgEsc(raw?JSON.stringify(raw,null,2):'No API response was saved for this order.')+'</pre></div></body></html>';
  if(win){win.document.open();win.document.write(html);win.document.close()}
}
async function openLikesInvoice(id){
  const win=window.open('','_blank');
  const resp=await fetch('/api/likes/invoice/'+encodeURIComponent(id)+'/html',{headers:{'X-Token':token}});
  if(!resp.ok){if(win)win.close();let j={};try{j=await resp.json()}catch(e){}return toast(j.error||'Could not create invoice.')}
  const html=await resp.text();
  if(win){win.document.open();win.document.write(html);win.document.close()}
}

function applyProductAccess(){
  if(!S||!current)return;
  const admin=S.role==='admin';
  const pages={glory:'[data-page="gloryshop"]',likes:'[data-page="likes"]',keys:'[data-page="generator"]'};
  if(!admin){
    Object.keys(pages).forEach(k=>{
      const off=(S.disabled_products||[]).includes(k)||(S.hidden_products||[]).includes(k);
      document.querySelectorAll(pages[k]).forEach(x=>{
        if(off)x.style.display='none';
        else if(k!=='keys')x.style.display='';
      });
    });
  }
  const isRes=S.role==='reseller'&&!S.sub;
  if(S.sub&&!admin){document.querySelectorAll('[data-page="gloryshop"],[data-page="generator"],[data-page="keys"],[data-page="stock"],[data-page="analytics"],[data-page="topup"],[data-page="support"]').forEach(x=>x.style.display='none')}
  document.querySelectorAll('[data-page="subres"]').forEach(x=>x.style.display=isRes?'':'none');
}
async function loadProductGlobal(){
  if(!S)return;
  const off=S.disabled_products||[];
  $('pgGlory').checked=!off.includes('glory');$('pgLikes').checked=!off.includes('likes');$('pgKeys').checked=!off.includes('keys');
}
async function setProductGlobal(key,on){
  const r=await api('/api/admin/products',{product:key,enabled:on});
  toast(r.ok?'Saved. Customers have been notified.':(r.data.error||'Could not save.'));
  await refresh(true);loadProductGlobal();
}
async function loadPaAccounts(){
  const r=await api('/api/admin/accounts');
  if(!r.ok)return;
  $('paAcct').innerHTML=(r.data.accounts||[]).filter(a=>a.role!=='admin').map(a=>'<option value="'+ffgEsc(a.name)+'">'+ffgEsc(a.name)+' ('+ffgEsc(a.role)+')</option>').join('');
}
async function loadProductAccess(){
  const name=$('paAcct').value;
  const r=await api('/api/admin/accounts');
  const a=(r.data.accounts||[]).find(x=>x.name===name);
  if(!a)return toast('Choose an account.');
  const hidden=(a.hidden_products||'').split(',');
  $('paGlory').checked=!hidden.includes('glory');$('paLikes').checked=!hidden.includes('likes');$('paKeys').checked=!hidden.includes('keys');
  $('paMsg').textContent='Loaded '+name+'.';
}
async function saveProductAccess(){
  const r=await api('/api/admin/product-access',{name:$('paAcct').value,products:{glory:$('paGlory').checked,likes:$('paLikes').checked,keys:$('paKeys').checked}});
  $('paMsg').textContent=r.ok?'Saved for this account.':(r.data.error||'Could not save.');
}
let seenNoteIds=null;
async function loadNotes(){
  const r=await api('/api/site-notices');
  if(!r.ok)return;
  const items=r.data.items||[],unread=r.data.unread||0;
  const badge=$('bellCount');
  if(badge){badge.textContent=unread?String(unread):'';badge.style.display=unread?'flex':'none'}
  syncFloating();
  if(seenNoteIds===null){seenNoteIds=new Set(items.map(x=>x.id))}
  else{items.filter(x=>!seenNoteIds.has(x.id)).forEach(x=>{seenNoteIds.add(x.id);if(!x.is_read)toast(x.title)})}
  const list=$('notesList');
  if(list)list.innerHTML=items.length?items.map(x=>'<div style="padding:10px 0;border-bottom:1px solid #2a2140;'+(x.is_read?'opacity:.6':'')+'"><b>'+ffgEsc(x.title)+'</b><div class="muted">'+ffgEsc(x.body)+'</div><div class="muted">'+ffgEsc(x.created)+'</div></div>').join(''):'<div class="empty">No notifications.</div>';
}
function toggleNotes(){
  const p=$('notesPanel');if(!p)return;
  const open=p.style.display==='block';
  p.style.display=open?'none':'block';
  if(!open)api('/api/site-notices/read',{ids:'all'}).then(()=>loadNotes());
}
let deferredInstall=null;
function isInstalled(){return window.matchMedia&&window.matchMedia('(display-mode: standalone)').matches||window.navigator.standalone===true}
function installApp(){
  if(deferredInstall){deferredInstall.prompt();deferredInstall.userChoice.then(()=>{deferredInstall=null;hideInstallBtn()});return}
  const ios=/iphone|ipad|ipod/i.test(navigator.userAgent);
  toast(ios?'On iPhone: tap the Share button, then "Add to Home Screen".':'To install: open the menu in Chrome or Edge and choose "Install app".');
}
function hideInstallBtn(){const b=$('installBtn');if(b)b.style.display='none'}
function syncFloating(){
  const logged=!!(token&&current);
  const bell=$('bellBtn');if(bell)bell.style.display=logged?'flex':'none';
  const panel=$('notesPanel');if(panel&&!logged)panel.style.display='none';
}
function initExtras(){
  if(!document.body)return;
  if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{});
  syncFloating();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',initExtras);else initExtras();
const LP_CSS = '.lp-ov{position:fixed;inset:0;z-index:99999;background:rgba(3,2,8,.62);display:flex;align-items:center;justify-content:center;padding:14px;animation:lpFade .3s ease both}@keyframes lpFade{from{opacity:0}to{opacity:1}}.lp-wrap{position:relative;width:min(470px,94vw);margin-top:70px;animation:lpPop .55s cubic-bezier(.2,1.35,.4,1) both}@keyframes lpPop{from{transform:scale(.72) translateY(24px);opacity:0}to{transform:none;opacity:1}}.lp-wrap.lp-out{animation:lpOut .28s ease both}@keyframes lpOut{to{transform:scale(.9);opacity:0}}.lp-hero{position:absolute;left:50%;top:-74px;width:200px;height:150px;transform:translateX(-50%);pointer-events:none}.lp-ring{position:absolute;left:50%;top:58%;width:220px;height:70px;transform:translate(-50%,-50%);border-radius:50%;border:3px solid #c084fc;box-shadow:0 0 22px #a855f7,0 0 46px rgba(168,85,247,.6);animation:lpSpin 3s linear infinite}@keyframes lpSpin{from{transform:translate(-50%,-50%) rotateX(68deg) rotateZ(0)}to{transform:translate(-50%,-50%) rotateX(68deg) rotateZ(360deg)}}.lp-crown{position:absolute;left:50%;top:-6px;width:64px;transform:translateX(-50%);filter:drop-shadow(0 0 8px #facc15);animation:lpBob 2.4s ease-in-out infinite}@keyframes lpBob{0%,100%{transform:translateX(-50%) translateY(0)}50%{transform:translateX(-50%) translateY(-5px)}}.lp-thumb{position:absolute;left:50%;top:22px;width:92px;transform:translateX(-50%);fill:#fff;filter:drop-shadow(0 0 12px #a855f7) drop-shadow(0 0 4px #e9d5ff);animation:lpThumb .9s ease-in-out infinite alternate}@keyframes lpThumb{from{transform:translateX(-50%) scale(1)}to{transform:translateX(-50%) scale(1.07)}}.lp-float{position:absolute;width:26px;fill:#c084fc;filter:drop-shadow(0 0 6px #a855f7);opacity:.9;animation:lpFloat 2.6s ease-in-out infinite}@keyframes lpFloat{0%,100%{transform:translateY(0)}50%{transform:translateY(-8px)}}.lp-box{position:relative;padding:44px 18px 16px;border-radius:14px;background:linear-gradient(180deg,#130c24 0%,#0a0616 100%);border:2px solid #9333ea;box-shadow:0 0 22px rgba(147,51,234,.75),inset 0 0 26px rgba(147,51,234,.2);text-align:center;color:#fff;clip-path:polygon(4% 0,96% 0,100% 6%,100% 94%,96% 100%,4% 100%,0 94%,0 6%)}.lp-x{position:absolute;top:-16px;right:-16px;width:36px;height:36px;border-radius:9px;border:2px solid #a855f7;background:#120a22;color:#e9d5ff;font-size:20px;line-height:1;cursor:pointer;display:flex;align-items:center;justify-content:center;transition:transform .2s;z-index:3}.lp-x:hover{transform:rotate(90deg)}.lp-title{display:flex;align-items:center;justify-content:center;gap:10px;margin:0 0 14px;font-size:30px;font-style:italic;font-weight:800;letter-spacing:.3px;animation:lpUp .45s .2s ease both}.lp-title span{color:#d946ef;text-shadow:0 0 12px rgba(217,70,239,.7)}.lp-check{width:36px;height:36px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#4ade80,#16a34a);box-shadow:0 0 16px rgba(34,197,94,.9);display:flex;align-items:center;justify-content:center;flex:none}.lp-check svg{width:20px;height:20px}.lp-check path{stroke-dasharray:30;stroke-dashoffset:30;animation:lpDraw .45s .45s ease forwards}@keyframes lpDraw{to{stroke-dashoffset:0}}.lp-info{display:flex;align-items:center;border:1.5px solid #7e22ce;border-radius:8px;padding:10px 12px;background:rgba(88,28,135,.12);animation:lpUp .45s .3s ease both}.lp-col{flex:1;min-width:0;display:flex;align-items:center;gap:10px;text-align:left}.lp-col.r{justify-content:flex-start}.lp-ico{width:28px;height:28px;flex:none;fill:#c084fc}.lp-col small{display:block;color:#c4b5fd;font-size:12px;font-style:italic}.lp-col b{display:block;font-size:16px;font-style:italic;word-break:break-all}.lp-sep{width:1px;align-self:stretch;background:#7e22ce;margin:0 4px}.lp-pill{position:relative;margin:14px auto 0;padding:6px 16px;width:86%;border-radius:12px;border:2px solid #a855f7;background:linear-gradient(90deg,#5b21b6,#a21caf 52%,#6d28d9);box-shadow:0 0 22px rgba(192,38,211,.7),inset 0 0 14px rgba(255,255,255,.1);display:flex;align-items:center;justify-content:center;gap:12px;animation:lpUp .45s .4s ease both}.lp-heart{width:36px;height:36px;fill:#f0abfc;filter:drop-shadow(0 0 8px #e879f9);animation:lpBeat 1s ease-in-out infinite}@keyframes lpBeat{0%,100%{transform:scale(1)}50%{transform:scale(1.15)}}.lp-num{font-size:48px;font-style:italic;font-weight:900;line-height:1;font-variant-numeric:tabular-nums;text-shadow:0 0 12px rgba(255,255,255,.35)}.lp-unit{font-size:24px;font-style:italic;font-weight:800}.lp-how{margin-top:6px;font-size:12px;font-style:italic;color:#f5d0fe;animation:lpUp .45s .45s ease both}.lp-msg{display:flex;align-items:center;gap:8px;margin:14px 0 0;font-size:13px;font-style:italic;color:#f3e8ff;animation:lpUp .45s .5s ease both}.lp-msg i{flex:1;height:1px;background:linear-gradient(90deg,transparent,#a855f7)}.lp-msg i:last-child{background:linear-gradient(90deg,#a855f7,transparent)}.lp-msg em{color:#4ade80;font-style:italic;font-weight:700}.lp-ok{display:flex;align-items:center;justify-content:center;gap:8px;margin:14px auto 0;width:150px;padding:9px 0;border-radius:9px;border:2px solid #c084fc;background:linear-gradient(90deg,#6d28d9,#9333ea);color:#fff;font-size:17px;font-style:italic;font-weight:800;cursor:pointer;box-shadow:0 0 16px rgba(168,85,247,.7);animation:lpUp .45s .6s ease both}.lp-ok:hover{filter:brightness(1.12)}.lp-ok svg{width:18px;height:18px}@keyframes lpUp{from{transform:translateY(10px);opacity:0}to{transform:none;opacity:1}}';
function showLikesDone(o){
  if(!document.getElementById('lpStyle')){const st=document.createElement('style');st.id='lpStyle';st.textContent=LP_CSS;document.head.appendChild(st)}
  document.querySelectorAll('.lp-ov').forEach(x=>x.remove());
  const esc=x=>String(x==null?'':x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const THUMB='M2 21h4V9H2v12zm20-11c0-1.1-.9-2-2-2h-6.3l.95-4.57.03-.32c0-.41-.17-.79-.44-1.06L13.17 1 7.59 6.59C7.22 6.95 7 7.45 7 8v10c0 1.1.9 2 2 2h9c.83 0 1.54-.5 1.84-1.22l3.02-7.05c.09-.23.14-.47.14-.73v-2z';
  const ov=document.createElement('div');ov.className='lp-ov';
  ov.innerHTML='<div class="lp-wrap">'
    +'<div class="lp-hero">'
      +'<svg class="lp-crown" viewBox="0 0 64 40"><path d="M4 34 L8 10 L22 22 L32 4 L42 22 L56 10 L60 34 Z" fill="#facc15" stroke="#fde047" stroke-width="2" stroke-linejoin="round"/><circle cx="32" cy="4" r="3" fill="#fef08a"/><circle cx="8" cy="10" r="2.5" fill="#fef08a"/><circle cx="56" cy="10" r="2.5" fill="#fef08a"/></svg>'
      +'<svg class="lp-thumb" viewBox="0 0 24 24"><path d="'+THUMB+'"/></svg>'
      +'<svg class="lp-float" style="left:-6px;top:30px;animation-delay:.2s" viewBox="0 0 24 24"><path d="'+THUMB+'"/></svg>'
      +'<svg class="lp-float" style="right:-4px;top:44px;animation-delay:.6s" viewBox="0 0 24 24"><path d="'+THUMB+'"/></svg>'
      +'<svg class="lp-float" style="left:18px;top:-6px;width:18px;animation-delay:1s" viewBox="0 0 24 24"><path d="'+THUMB+'"/></svg>'
      +'<svg class="lp-float" style="right:18px;top:-2px;width:18px;animation-delay:1.4s" viewBox="0 0 24 24"><path d="'+THUMB+'"/></svg>'
    +'</div>'
    +'<div class="lp-box" role="dialog" aria-modal="true">'
      +'<button class="lp-x" type="button" aria-label="Close">&times;</button>'
      +'<h2 class="lp-title"><span class="lp-check"><svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></span>Likes <span>Purchased!</span></h2>'
      +'<div class="lp-info">'
        +'<div class="lp-col"><svg class="lp-ico" viewBox="0 0 24 24"><circle cx="12" cy="7.5" r="4.2"/><path d="M4 21c0-4.4 3.6-7.5 8-7.5s8 3.1 8 7.5z"/></svg><div><small>Player Name :</small><b>'+esc(o.name)+'</b></div></div>'
        +'<div class="lp-sep"></div>'
        +'<div class="lp-col r"><svg class="lp-ico" viewBox="0 0 24 24"><path d="M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zm8 4a2.6 2.6 0 1 0 0 5.2A2.6 2.6 0 0 0 12 8zm-5.5 9c.6-2 2.7-3 5.5-3s4.9 1 5.5 3z"/></svg><div><small>ID :</small><b>'+esc(o.uid)+'</b></div></div>'
      +'</div>'
      +'<div class="lp-pill"><svg class="lp-heart" viewBox="0 0 24 24"><path d="M12 21s-7.5-4.6-9.6-9.1C.9 8.6 2.6 5 6.2 5c2.1 0 3.4 1.2 4.3 2.4C11.4 6.2 12.7 5 14.8 5c3.6 0 5.3 3.6 3.8 6.9C19.5 16.4 12 21 12 21z"/></svg><span class="lp-num" id="lpNum">0</span><span class="lp-unit">Likes</span></div>'
      +(o.sub?'<div class="lp-how">'+esc(o.sub)+'</div>':'')
      +'<div class="lp-msg"><i></i><span>Your likes have been <em>successfully</em> added!</span><i></i></div>'
      +'<button class="lp-ok" type="button"><svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>OK</button>'
    +'</div></div></div>';
  document.body.appendChild(ov);
  const wrap=ov.querySelector('.lp-wrap');
  const close=()=>{wrap.classList.add('lp-out');setTimeout(()=>ov.remove(),260)};
  ov.querySelector('.lp-x').onclick=close;ov.querySelector('.lp-ok').onclick=close;
  ov.onclick=e=>{if(e.target===ov)close()};
  const num=document.getElementById('lpNum'),target=parseInt(String(o.total),10)||0,t0=performance.now();
  (function step(now){const t=Math.min(1,(now-t0)/1100);num.textContent=Math.round(target*(1-Math.pow(1-t,3)));if(t<1&&ov.isConnected)requestAnimationFrame(step)})(t0);
}
async function changeRole(){
  const name=$('roleUser').value,role=$('roleNew').value;
  if(!name)return toast('Choose a user.');
  if(!confirm('Change '+name+' to '+role+'? They will be signed out and must sign in again.'))return;
  const r=await api('/api/admin/role',{name,role});
  $('roleMsg').textContent=r.ok?'Role changed. They must sign in again.':(r.data.error||'Could not change role.');
  if(r.ok){toast('Role changed.');await refresh(false)}
}

document.querySelectorAll('.lx-links a').forEach(a=>a.addEventListener('click',e=>{e.preventDefault();toast(a.textContent+' page: add the link in the code.')}));
</script>
</body>
</html>
'''

def tx():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return closing(c)

def money(x):
    return round(float(x or 0), 6)

def now_sl():
    return datetime.now(SL_TZ)

def sl_stamp():
    return now_sl().strftime('%Y-%m-%d %H:%M')

def lkr(usd):
    return 'Rs {:,.2f}'.format(float(usd or 0) * USD_LKR_RATE)

def init_db():
    with tx() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY, pass TEXT, role TEXT, coins REAL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS prices(reseller TEXT, product TEXT, duration TEXT, amount REAL,
            PRIMARY KEY(reseller, product, duration));
        CREATE TABLE IF NOT EXISTS inventory(id TEXT PRIMARY KEY, product TEXT, duration TEXT, key TEXT);
        CREATE TABLE IF NOT EXISTS assigned(id TEXT PRIMARY KEY, product TEXT, duration TEXT, key TEXT,
            owner TEXT, date TEXT);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, name TEXT, created INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS products(name TEXT PRIMARY KEY, pos INTEGER);
        CREATE TABLE IF NOT EXISTS durations(label TEXT PRIMARY KEY, amount INTEGER, unit TEXT,
            price REAL, pos INTEGER);
        CREATE TABLE IF NOT EXISTS product_prices(product TEXT, duration TEXT, price REAL,
            PRIMARY KEY(product, duration));
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS transactions(id TEXT PRIMARY KEY, time TEXT, user TEXT, kind TEXT,
            amount REAL, product TEXT, duration TEXT, qty INTEGER, by TEXT, keys TEXT, balance REAL, note TEXT);
        CREATE TABLE IF NOT EXISTS ffglory_orders(id TEXT PRIMARY KEY, user TEXT, region_id TEXT, region_name TEXT, tier TEXT, clan_id TEXT, group_id TEXT, price REAL, status TEXT, created TEXT);
        CREATE TABLE IF NOT EXISTS ffglory_activity(id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT, user TEXT, actor TEXT, role TEXT, group_id TEXT, action TEXT, detail TEXT);
        CREATE TABLE IF NOT EXISTS likes_orders(id TEXT PRIMARY KEY, created TEXT, user TEXT, seller_role TEXT, uid TEXT, nickname TEXT, server TEXT, kind TEXT, pack TEXT, days INTEGER, likes_before INTEGER, likes_after INTEGER, likes_given INTEGER, charged REAL, status TEXT, note TEXT);
        CREATE TABLE IF NOT EXISTS site_notices(id TEXT PRIMARY KEY, created TEXT, target TEXT, title TEXT, body TEXT);
        CREATE TABLE IF NOT EXISTS site_notice_reads(user TEXT, nid TEXT, PRIMARY KEY(user, nid));
        CREATE TABLE IF NOT EXISTS ffglory_invoices(id TEXT PRIMARY KEY, invoice_no TEXT UNIQUE, user TEXT, group_id TEXT UNIQUE, created TEXT, data TEXT);
        CREATE TABLE IF NOT EXISTS topup_requests(id TEXT PRIMARY KEY, user TEXT, amount REAL, method TEXT,
            reference TEXT, status TEXT DEFAULT 'pending', created TEXT, screenshot BLOB,
            screenshot_name TEXT, screenshot_type TEXT, reviewed_by TEXT, reviewed_at TEXT, admin_note TEXT);
        CREATE TABLE IF NOT EXISTS support_tickets(id TEXT PRIMARY KEY, user TEXT, subject TEXT, category TEXT,
            status TEXT DEFAULT 'open', created TEXT, updated TEXT);
        CREATE TABLE IF NOT EXISTS support_messages(id TEXT PRIMARY KEY, ticket_id TEXT, sender TEXT,
            role TEXT, message TEXT, created TEXT);
        CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT, user TEXT, role TEXT,
            event TEXT, detail TEXT);
        CREATE TABLE IF NOT EXISTS downloads(id TEXT PRIMARY KEY, title TEXT, product TEXT, url TEXT,
            file_data BLOB, file_name TEXT, file_type TEXT, created TEXT);
        """)
        try:
            c.execute('ALTER TABLE sessions ADD COLUMN created INTEGER DEFAULT 0')
        except sqlite3.OperationalError:
            pass
        try:
            c.execute('ALTER TABLE users ADD COLUMN plain TEXT DEFAULT ""')
        except sqlite3.OperationalError:
            pass
        for stmt in ("ALTER TABLE users ADD COLUMN email TEXT DEFAULT ''",
                     "ALTER TABLE users ADD COLUMN avatar TEXT DEFAULT ''"):
            try:
                c.execute(stmt)
            except sqlite3.OperationalError:
                pass
        for stmt in ("ALTER TABLE users ADD COLUMN webhook TEXT DEFAULT ''",
                     "ALTER TABLE users ADD COLUMN hidden_products TEXT DEFAULT ''",
                     "ALTER TABLE likes_orders ADD COLUMN balance_before REAL",
                     "ALTER TABLE likes_orders ADD COLUMN balance_after REAL",
                     "ALTER TABLE likes_orders ADD COLUMN raw TEXT",
                     "ALTER TABLE likes_orders ADD COLUMN upstream_id TEXT",
                     "ALTER TABLE likes_orders ADD COLUMN region TEXT",
                     "ALTER TABLE likes_orders ADD COLUMN end_at TEXT",
                     "ALTER TABLE likes_orders ADD COLUMN days_remaining INTEGER",
                     "ALTER TABLE likes_orders ADD COLUMN requested_by TEXT",
                     "ALTER TABLE downloads ADD COLUMN tier INTEGER DEFAULT 0",
                     "ALTER TABLE users ADD COLUMN sub_limit INTEGER DEFAULT -1",
                     "ALTER TABLE users ADD COLUMN download_locked INTEGER DEFAULT 0",
                     "ALTER TABLE users ADD COLUMN topup_limit REAL DEFAULT 0",
                     "ALTER TABLE users ADD COLUMN parent TEXT DEFAULT ''",
                     "ALTER TABLE transactions ADD COLUMN admin_share REAL DEFAULT 0",
                     "ALTER TABLE transactions ADD COLUMN margin REAL DEFAULT 0",
                     "ALTER TABLE transactions ADD COLUMN counterparty TEXT DEFAULT ''"):
            try:
                c.execute(stmt)
            except sqlite3.OperationalError:
                pass
        OLD_ADMIN = '-@ShadowXcheatZz'
        if (c.execute('SELECT 1 FROM users WHERE name = ?', (OLD_ADMIN,)).fetchone()
                and not c.execute('SELECT 1 FROM users WHERE name = ?', (DEFAULT_ADMIN_USER,)).fetchone()):
            for table, col in (('users', 'name'), ('sessions', 'name'), ('transactions', 'user'),
                               ('transactions', 'by'), ('assigned', 'owner'), ('prices', 'reseller'),
                               ('topup_requests', 'user'), ('support_tickets', 'user'),
                               ('support_messages', 'sender'), ('activity', 'user'),
                               ('ffglory_activity', 'user'), ('ffglory_activity', 'actor')):
                try:
                    c.execute(f'UPDATE {table} SET {col} = ? WHERE {col} = ?', (DEFAULT_ADMIN_USER, OLD_ADMIN))
                except sqlite3.OperationalError:
                    pass
        if not c.execute("SELECT 1 FROM users WHERE role = 'admin'").fetchone():
            admin_user = os.environ.get('ADMIN_USER', '').strip() or DEFAULT_ADMIN_USER
            env_pass = os.environ.get('ADMIN_PASS', '')
            admin_hash = generate_password_hash(env_pass) if env_pass else DEFAULT_ADMIN_PASS_HASH
            c.execute('INSERT INTO users(name, pass, role, coins) VALUES(?,?,?,?)', (admin_user, admin_hash, 'admin', 0))
        c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('payment_instructions','')")
        c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('support_email','')")
        c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('discord_hook_orders','')")
        c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('discord_hook_online','')")
        c.commit()

init_db()

def body():
    raw = request.get_data(cache=True)
    if raw[:2] == b'\x1f\x8b':
        import gzip
        try:
            raw = gzip.decompress(raw)
            return json.loads(raw.decode('utf-8')) or {}
        except Exception:
            return {}
    return request.get_json(silent=True) or {}

def current_user():
    t = request.headers.get('X-Token', '')
    if not t:
        return None
    with tx() as c:
        r = c.execute('SELECT s.token, s.created, u.name, u.role FROM sessions s '
                      'JOIN users u ON u.name = s.name WHERE s.token = ?', (t,)).fetchone()
        if not r:
            return None
        if int(time.time()) - int(r['created'] or 0) > SESSION_SECONDS:
            c.execute('DELETE FROM sessions WHERE token = ?', (t,))
            c.commit()
            return None
        return r

def unlock_state(c, name):
    total = money(c.execute("SELECT COALESCE(SUM(amount),0) FROM topup_requests WHERE user = ? AND status = 'approved'",
                            (name,)).fetchone()[0])
    r = c.execute("SELECT value FROM settings WHERE key = 'topup_unlock_step'").fetchone()
    try:
        step = float(r['value']) if r else 10.0
    except (TypeError, ValueError):
        step = 10.0
    if step <= 0:
        step = 10.0
    row = c.execute('SELECT download_locked FROM users WHERE name = ?', (name,)).fetchone()
    return {'level': int(total // step), 'total': total, 'step': step,
            'account_locked': bool(row and row['download_locked'])}

def need(role=None):
    u = current_user()
    if not u:
        return None, (jsonify({'error': 'Please sign in again.'}), 401)
    if role and u['role'] != role:
        return None, (jsonify({'error': 'Not allowed.'}), 403)
    return u, None

PERM_KEYS = ['products', 'subs', 'keys', 'resellers', 'balance', 'prices']
DEFAULT_FIN_PERMS = {'products': True, 'subs': True, 'keys': False, 'resellers': False, 'balance': False, 'prices': False}

def fin_perms(c):
    row = c.execute("SELECT value FROM settings WHERE key='financial_perms'").fetchone()
    try:
        saved = json.loads(row['value']) if row and row['value'] else {}
    except Exception:
        saved = {}
    return {k: bool(saved.get(k, DEFAULT_FIN_PERMS[k])) for k in PERM_KEYS}

def need_perm(perm):
    u, err = need()
    if err:
        return None, err
    if u['role'] == 'admin':
        return u, None
    if u['role'] == 'financial':
        with tx() as c:
            if fin_perms(c)[perm]:
                return u, None
    return None, (jsonify({'error': 'Your financial admin account is not allowed to do this.'}), 403)

def price_for(c, reseller, product, duration):
    r = c.execute('SELECT amount FROM prices WHERE reseller=? AND product=? AND duration=?',
                  (reseller, product, duration)).fetchone()
    if r:
        return money(r['amount'])
    p = c.execute('SELECT price FROM product_prices WHERE product=? AND duration=?',
                  (product, duration)).fetchone()
    return money(p['price']) if p else None

def price_map(c, reseller):
    return {f"{p['product']}|{p['duration']}": money(p['amount']) for p in
            c.execute('SELECT product, duration, amount FROM prices WHERE reseller=?', (reseller,))}

def catalog(c):
    products = [r['name'] for r in c.execute('SELECT name FROM products ORDER BY pos, name')]
    details = [dict(r) for r in c.execute('SELECT label, amount, unit, price FROM durations ORDER BY pos, rowid')]
    details.sort(key=lambda d: (UNITS.index(d['unit']) if d['unit'] in UNITS else 99, d['amount'] or 0))
    return products, details

def valid_pair(c, product, duration):
    return (c.execute('SELECT 1 FROM products WHERE name = ?', (product,)).fetchone() is not None
            and c.execute('SELECT 1 FROM durations WHERE label = ?', (duration,)).fetchone() is not None)

def build_label(amount, unit):
    if unit not in UNITS:
        raise ValueError('bad unit')
    if unit == 'Lifetime':
        return 'Lifetime', 0
    n = int(amount)
    if n < 1 or n > 9999:
        raise ValueError('bad amount')
    return f"{n} {unit}" + ('' if n == 1 else 's'), n

def record_tx(c, user, kind, amount, by, product='', duration='', qty=0, keys='', note='',
              admin_share=0, margin=0, counterparty=''):
    bal = c.execute('SELECT coins FROM users WHERE name = ?', (user,)).fetchone()['coins']
    c.execute('INSERT INTO transactions(id,time,user,kind,amount,product,duration,qty,by,keys,balance,note,'
              'admin_share,margin,counterparty) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
              (uuid.uuid4().hex, sl_stamp(), user, kind, money(amount),
               product, duration, qty, by, keys, money(bal), note,
               money(admin_share), money(margin), counterparty))
    personal_notify_c(c, user, 'Wallet update', [('Change', usd_both(amount)), ('New balance', usd_both(bal)), ('Type', kind), ('Note', note or '-')])


# ---------- Discord notifications (2 webhooks) ----------
HOOK_KEYS = {'orders': 'discord_hook_orders', 'online': 'discord_hook_online', 'backup': 'discord_hook_backup'}
HOOK_LABELS = {'orders': 'Payments & orders', 'online': 'Online activity', 'backup': 'Backup'}
HOOK_RE = re.compile(r'^https://(?:(?:ptb|canary)\.)?(?:discord|discordapp)\.com/api(?:/v\d+)?/webhooks/\d+/[\w-]+/?$')
COLORS = {'green': 0x22C55E, 'red': 0xFF3B5C, 'purple': 0x8B5CF6, 'amber': 0xF59E0B, 'blue': 0x38BDF8, 'grey': 0x94A3B8}

def sl_pretty():
    return now_sl().strftime('%a %d %b %Y, %I:%M:%S %p') + ' (Sri Lanka)'

def get_hook(kind):
    try:
        with tx() as c:
            r = c.execute('SELECT value FROM settings WHERE key=?', (HOOK_KEYS[kind],)).fetchone()
        return (r['value'] if r else '') or ''
    except Exception:
        return ''

def _post_hook(hook, payload):
    req = urllib.request.Request(hook, data=json.dumps(payload).encode('utf-8'),
                                 headers={'Content-Type': 'application/json',
                                          'User-Agent': 'DiscordBot (shadowx-dashboard, 1.0)'})
    urllib.request.urlopen(req, timeout=8).read()

def discord_send(kind, title, fields, color='purple', sync=False):
    """Send one embed. Runs in a background thread so the dashboard never waits on Discord."""
    hook = get_hook(kind)
    if not hook:
        return (False, 'No webhook saved.') if sync else None
    fields = list(fields) + [('🕒 Time', sl_pretty())]
    payload = {'username': 'ShadowXcheatZz Dashboard',
               'embeds': [{'title': title, 'color': COLORS.get(color, COLORS['purple']),
                           'fields': [{'name': n, 'value': (str(v) or '-')[:900], 'inline': i}
                                      for n, v, i in [(f[0], f[1], (f[2] if len(f) > 2 else True)) for f in fields]]}]}
    if sync:
        try:
            _post_hook(hook, payload)
            return True, 'Sent.'
        except Exception as e:
            return False, 'Discord refused the message: ' + str(e)[:120]
    def run():
        try:
            _post_hook(hook, payload)
        except Exception as e:
            app.logger.warning('Discord webhook failed: %s', e)
    threading.Thread(target=run, daemon=True).start()

def log_activity(user, role, event, detail=''):
    try:
        with tx() as c:
            c.execute('INSERT INTO activity(time,user,role,event,detail) VALUES(?,?,?,?,?)',
                      (sl_stamp(), user, role, event, detail[:200]))
            c.execute('DELETE FROM activity WHERE id < (SELECT MAX(id) FROM activity) - 5000')
            c.commit()
    except Exception as e:
        app.logger.warning('activity log failed: %s', e)

def touch_presence(name, role):
    """Mark the user as seen; announce them if they were away (or never seen since the server started)."""
    now = time.time()
    last = LAST_SEEN.get(name)
    LAST_SEEN[name] = now
    if last is None or now - last > AWAY_SECONDS:
        log_activity(name, role, 'online', 'Opened the dashboard')
        discord_send('online', '🟢 ' + name + ' is online',
                     [('👤 User', name), ('🎭 Role', role.title()), ('📍 Status', 'Using the dashboard now')], 'green')

def is_maintenance(c):
    r = c.execute("SELECT value FROM settings WHERE key='maintenance'").fetchone()
    return bool(r and r['value'] == '1')

@app.route('/api/status')
def status():
    with tx() as c:
        return jsonify({'maintenance': is_maintenance(c)})

@app.route('/api/maintenance', methods=['POST'])
def set_maintenance():
    u, err = need('admin')
    if err:
        return err
    on = bool(body().get('on'))
    with tx() as c:
        c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)', ('maintenance', '1' if on else '0'))
        c.commit()
    discord_send('orders', '🛠️ Maintenance ' + ('ON' if on else 'OFF'), [('🛡️ By', u['name'])], 'amber' if on else 'green')
    return jsonify({'ok': True, 'maintenance': on})


# FFGlory API proxy. The private account key is read only from the hosting environment.
# It is never embedded in INDEX_HTML or returned by any dashboard endpoint.
FFGLORY_BASE = 'https://ffglory.pro'
FFGLORY_MASTER_KEY = '22e15fc938aef0cf08bff1a4dd7a4aaa'
FFGLORY_HTTP_TIMEOUT = 8


def ffglory_request(method, path, payload=None):
    key = os.environ.get('FFGLORY_API_KEY', '').strip()
    if not key:
        raise RuntimeError('FFGlory is not configured. Add FFGLORY_API_KEY in your hosting environment, then restart the app.')

    from urllib.parse import urlencode
    method = str(method).upper()
    if method not in ('GET', 'POST'):
        raise RuntimeError('Unsupported FFGlory request method.')
    if not path.startswith('/api/') or path.startswith('//'):
        raise RuntimeError('Invalid FFGlory API path.')

    # FFGlory requires the account key as api_key and its published shared key in x-api-key.
    url = FFGLORY_BASE + path + '?' + urlencode({'api_key': key})
    data = json.dumps(payload).encode('utf-8') if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        'x-api-key': FFGLORY_MASTER_KEY,
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        'User-Agent': 'ShadowXcheatZz-Dashboard/1.0'
    })
    try:
        with urllib.request.urlopen(req, timeout=FFGLORY_HTTP_TIMEOUT) as response:
            raw = response.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise RuntimeError('FFGlory returned an unexpectedly large response.')
            if not raw:
                return {}
            try:
                parsed = json.loads(raw.decode('utf-8', 'replace'))
            except (TypeError, ValueError):
                raise RuntimeError('FFGlory returned an invalid response. Please try again.')
            return parsed
    except urllib.error.HTTPError as exc:
        raw = exc.read(64 * 1024).decode('utf-8', 'replace')
        try:
            detail = json.loads(raw) if raw else {}
        except (TypeError, ValueError):
            detail = {}
        message = detail.get('error') if isinstance(detail, dict) else None
        if not message:
            message = 'FFGlory rejected the request (HTTP %s).' % exc.code
        raise ValueError(str(message)[:240])
    except (TimeoutError, urllib.error.URLError, OSError):
        raise RuntimeError('Could not reach FFGlory in time. Check the API service and try again.')


def log_ffglory_activity(c, user, actor, role, group_id, action, detail=''):
    c.execute('INSERT INTO ffglory_activity(created,user,actor,role,group_id,action,detail) VALUES(?,?,?,?,?,?,?)',
              (sl_stamp(), str(user or ''), str(actor or ''), str(role or ''), str(group_id or ''), str(action or '')[:40], str(detail or '')[:500]))

GLORY_PURCHASE_LOCK = threading.Lock()
def _glory_store_config(c):
    row=c.execute("SELECT value FROM settings WHERE key='ffglory_store_config'").fetchone()
    try:return json.loads(row['value']) if row and row['value'] else {}
    except Exception:return {}
def _glory_public_regions(pricing,config,role='reseller'):
    result=[]
    for r in pricing.get('regions',[]) if isinstance(pricing,dict) else []:
        rid=str(r.get('id') or ''); saved=config.get(rid,{})
        if not rid or r.get('enabled') is False or saved.get('enabled',True) is False:continue
        raw=saved.get('customer_price_rs',saved.get('price_rs',0)) if role=='customer' else saved.get('price_rs',0)
        price=money(raw)
        if price<=0:continue
        result.append({'id':rid,'region_name':str(r.get('region_name') or rid),'region_code':str(r.get('region_code') or rid),'tier':str(r.get('tier') or 'basic').lower(),'price_rs':price})
    return result
@app.route('/api/ffglory/store')
def ffglory_store_catalog():
    u,err=need()
    if err:return err
    if product_blocked(u,'glory'):return jsonify({'error':'This product is not available for your account.'}),403
    try:
        pricing=ffglory_request('GET','/api/pricing')
        with tx() as c:
            config=_glory_store_config(c)
            regions=_glory_public_regions(pricing,config,u['role'])
            for rg in regions:
                n=c.execute('SELECT value FROM settings WHERE key = ?',('glory_notice:'+str(rg.get('id')),)).fetchone()
                rg['notice']=n['value'] if n and n['value'] else ''
        return jsonify({'regions':regions})
    except (RuntimeError,ValueError) as exc:return jsonify({'error':str(exc)}),502
@app.route('/api/ffglory/store/notice',methods=['POST'])
def ffglory_region_notice():
    u,err=need('admin')
    if err:return err
    d=body()
    rid=str(d.get('region_id') or '').strip()[:80]
    msg=str(d.get('message') or '').strip()[:300]
    if not rid:return jsonify({'error':'Choose a region.'}),400
    set_setting('glory_notice:'+rid,msg)
    return jsonify({'ok':True})
@app.route('/api/ffglory/store/admin',methods=['GET','POST'])
def ffglory_store_admin():
    u,err=need('admin')
    if err:return err
    if request.method=='GET':
        try:
            with ThreadPoolExecutor(max_workers=2) as ex:
                fa=ex.submit(ffglory_request,'GET','/api/auth/me');fp=ex.submit(ffglory_request,'GET','/api/pricing')
                account=fa.result(timeout=FFGLORY_HTTP_TIMEOUT+2);pricing=fp.result(timeout=FFGLORY_HTTP_TIMEOUT+2)
            with tx() as c:config=_glory_store_config(c)
            regions=[]
            for r in pricing.get('regions',[]):
                rid=str(r.get('id') or '');saved=config.get(rid,{})
                regions.append({'id':rid,'region_name':r.get('region_name') or rid,'region_code':r.get('region_code') or rid,'tier':str(r.get('tier') or 'basic').lower(),'enabled':bool(saved.get('enabled',r.get('enabled',True)) and r.get('enabled',True)),'price_rs':money(saved.get('price_rs',0)),'customer_price_rs':money(saved.get('customer_price_rs',saved.get('price_rs',0)))})
            return jsonify({'account':{'basic_credits':account.get('basic_credits',0),'premium_credits':account.get('premium_credits',0)},'regions':regions})
        except (RuntimeError,ValueError,TimeoutError) as exc:return jsonify({'error':str(exc)}),502
    rows=body().get('regions')
    if not isinstance(rows,list) or len(rows)>300:return jsonify({'error':'Invalid region list.'}),400
    try:pricing=ffglory_request('GET','/api/pricing')
    except (RuntimeError,ValueError) as exc:return jsonify({'error':str(exc)}),502
    known={str(r.get('id')) for r in pricing.get('regions',[]) if r.get('id')};saved={}
    for row in rows:
        if not isinstance(row,dict):return jsonify({'error':'Invalid region row.'}),400
        rid=str(row.get('id') or '')
        try:price=float(row.get('price_rs'))
        except (TypeError,ValueError):return jsonify({'error':'Enter valid prices.'}),400
        if rid not in known or price<0 or price>100000000:return jsonify({'error':'Invalid region or price.'}),400
        try:cprice=float(row.get('customer_price_rs'))
        except (TypeError,ValueError):cprice=price
        if cprice<0 or cprice>100000000:return jsonify({'error':'Enter valid customer prices.'}),400
        saved[rid]={'enabled':bool(row.get('enabled')),'price_rs':round(price,2),'customer_price_rs':round(cprice,2)}
    with tx() as c:
        c.execute('INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)',('ffglory_store_config',json.dumps(saved)));c.commit()
    return jsonify({'ok':True})
@app.route('/api/ffglory/store/buy',methods=['POST'])
def ffglory_store_buy():
    u,err=need()
    if err:return err
    if product_blocked(u,'glory'):return jsonify({'error':'This product is not available for your account.'}),403
    if u['role'] not in ('reseller','customer'):return jsonify({'error':'Only reseller and customer accounts can buy from the Glory Store.'}),403
    d=body();region=str(d.get('region') or '').strip();clan=str(d.get('clan_id') or '').strip();rid=str(d.get('request_id') or '')[:80]
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,40}',region) or not re.fullmatch(r'[A-Za-z0-9_-]{1,40}',clan) or not rid:return jsonify({'error':'Enter valid region and clan ID.'}),400
    with GLORY_PURCHASE_LOCK:
        try:
            with tx() as c:
                c.execute('BEGIN IMMEDIATE')
                old=c.execute('SELECT * FROM ffglory_orders WHERE id=?',(rid,)).fetchone()
                if old:
                    if old['user']!=u['name']:return jsonify({'error':'Invalid request ID.'}),409
                    return jsonify({'ok':True,'group_id':old['group_id'],'charged':old['price'],'duplicate':True})
                pricing=ffglory_request('GET','/api/pricing');account=ffglory_request('GET','/api/auth/me')
                reg=next((r for r in pricing.get('regions',[]) if str(r.get('id'))==region and r.get('enabled',True)),None)
                if not reg:return jsonify({'error':'Region unavailable.'}),400
                cfg=_glory_store_config(c);saved=cfg.get(region,{})
                if not saved or not saved.get('enabled'):return jsonify({'error':'Admin has disabled this region.'}),400
                price=money(saved.get('customer_price_rs',saved.get('price_rs')) if u['role']=='customer' else saved.get('price_rs'))
                ind=indiv_price(c,u['name'],'indiv-glory',region)
                if ind is not None and ind>0:price=money(ind)
                if price<=0:return jsonify({'error':'Admin has not set a selling price.'}),400
                tier=str(reg.get('tier') or 'basic').lower();field='premium_credits' if tier=='premium' else 'basic_credits'
                if int(account.get(field) or 0)<1:return jsonify({'error':'Admin FFGlory '+tier+' credits are empty. Your wallet was not charged.'}),409
                wallet=c.execute("SELECT coins FROM users WHERE name=?",(u['name'],)).fetchone()
                if not wallet:return jsonify({'error':'Reseller wallet not found.'}),404
                if money(wallet['coins'])<price:return jsonify({'error':'Insufficient dashboard wallet. Required Rs '+format(price,',.2f')+'. No money was deducted.'}),400
                result=ffglory_request('POST','/api/client/auto-clan-group',{'region':region,'clan_id':clan})
                if not isinstance(result,dict) or result.get('success') is not True or not result.get('group_id'):raise RuntimeError('FFGlory did not confirm the launch. Wallet was not charged.')
                group=str(result['group_id'])[:120]
                c.execute("UPDATE users SET coins=coins-? WHERE name=? AND coins>=?",(price,u['name'],price))
                if c.rowcount!=1:raise RuntimeError('Wallet update failed after upstream launch. Contact admin and provide group ID '+group+'.')
                record_tx(c,u['name'],'ffglory',-price,u['name'],str(reg.get('region_name') or region),tier,1,group,note='FFGlory group '+group)
                c.execute('INSERT INTO ffglory_orders VALUES(?,?,?,?,?,?,?,?,?,?)',(rid,u['name'],region,str(reg.get('region_name') or region),tier,clan,group,price,'running',sl_stamp()))
                log_ffglory_activity(c,u['name'],u['name'],u['role'],group,'launch','Launched '+str(reg.get('region_name') or region)+' · Clan '+clan)
                c.commit()
                personal_notify_c(c, u['name'], 'Glory launched', [('Region', str(reg.get('region_name') or region)), ('Group ID', group), ('Tier', tier), ('Price', lkr(price))], 0x22C55E)
                backup_after_purchase()
                try:
                    discord_send('orders', '🎮 Glory launched', [('👤 Seller', u['name']), ('🌍 Region', str(reg.get('region_name') or region)),
                                 ('🛡️ Clan ID', clan), ('🧾 Group ID', group), ('🏷️ Tier', tier), ('💵 Charged', lkr(price))], 'purple')
                except Exception:
                    pass
                bal=c.execute('SELECT coins FROM users WHERE name=?',(u['name'],)).fetchone()['coins']
                return jsonify({'ok':True,'group_id':group,'charged':price,'wallet':money(bal)})
        except (RuntimeError,ValueError,TimeoutError) as exc:return jsonify({'error':str(exc)}),502
        except sqlite3.Error:app.logger.exception('FFGlory store purchase failed');return jsonify({'error':'Could not safely record purchase. Contact admin before retrying.'}),500
@app.route('/api/ffglory/store/orders')
def ffglory_store_orders():
    u,err=need()
    if err:return err
    if product_blocked(u,'glory'):return jsonify({'error':'This product is not available for your account.'}),403
    # Refresh status from the documented List My Groups endpoint when available.
    # Keep the locally saved order/history usable if the upstream service is temporarily offline.
    try:
        remote=ffglory_request('GET','/api/client/my-groups')
        if isinstance(remote,list):
            remote_by_id={str(g.get('group_id')):str(g.get('status') or 'unknown') for g in remote if isinstance(g,dict) and g.get('group_id')}
            with tx() as c:
                owned=c.execute('SELECT group_id,status FROM ffglory_orders WHERE user=?',(u['name'],)).fetchall()
                for row in owned:
                    if row['group_id'] in remote_by_id:
                        c.execute('UPDATE ffglory_orders SET status=? WHERE group_id=? AND user=?',(remote_by_id[row['group_id']],row['group_id'],u['name']))
                    elif row['status'] not in ('deleted','stopped'):
                        c.execute('UPDATE ffglory_orders SET status=? WHERE group_id=? AND user=?',('offline',row['group_id'],u['name']))
                c.commit()
    except (RuntimeError,ValueError):
        pass
    with tx() as c:
        rows=c.execute('SELECT * FROM ffglory_orders WHERE user=? ORDER BY created DESC LIMIT 100',(u['name'],)).fetchall()
    return jsonify({'orders':[dict(r) for r in rows]})
LIKES_BASE = os.environ.get('UCBOT_BASE', 'https://fflikes.ucbot.net').rstrip('/')
LIKES_SERVERS = ['BD']
LIKES_TIMEOUT = 15
LIKES_LAST_ACTION = {}
LIKES_GUARD = threading.Lock()
LIKES_CACHE = {}
LIKES_INFLIGHT = set()
LIKES_CACHE_SECONDS = 20

def likes_setting(c, key, default='0'):
    r = c.execute('SELECT value FROM settings WHERE key = ?', (key,)).fetchone()
    try:
        return float(r['value']) if r and r['value'] not in (None, '') else float(default)
    except (TypeError, ValueError):
        return float(default)

_LK_TL = threading.local()

def _likes_http(path_qs):
    import http.client, urllib.parse
    parts = urllib.parse.urlsplit(LIKES_BASE)
    for attempt in (1, 2):
        conn = getattr(_LK_TL, 'conn', None)
        if conn is None:
            cls = http.client.HTTPSConnection if parts.scheme == 'https' else http.client.HTTPConnection
            conn = cls(parts.netloc, timeout=LIKES_TIMEOUT)
            _LK_TL.conn = conn
        try:
            conn.request('GET', (parts.path or '') + path_qs, headers={'Accept': 'application/json'})
            resp = conn.getresponse()
            return resp.status, resp.read().decode('utf-8', 'replace')
        except Exception:
            try:
                conn.close()
            except Exception:
                pass
            _LK_TL.conn = None
            if attempt == 2:
                raise

def likes_request(path, params=None):
    import urllib.parse
    key = os.environ.get('UCBOT_API_KEY', '').strip()
    if not key:
        return None, 'The likes service is not set up yet. Ask the admin.'
    q = dict(params or {})
    q['api_key'] = key
    try:
        _status, text = _likes_http(path + '?' + urllib.parse.urlencode(q))
    except Exception:
        return None, 'The likes service is unreachable right now. You were not charged.'
    try:
        data = json.loads(text)
    except ValueError:
        return None, 'The likes service sent an unexpected answer. You were not charged.'
    return data, None

def likes_server_list(c):
    r = c.execute("SELECT value FROM settings WHERE key = 'likes_servers'").fetchone()
    raw = (r['value'] if r and r['value'] else 'BD')
    out = []
    for part in str(raw).split(','):
        code = part.strip().upper()
        if code and code not in out:
            out.append(code)
    return out or ['BD']

def likes_servers_now():
    with tx() as c:
        return likes_server_list(c)

def likes_role_key(c, name, role):
    if role == 'customer' or role == 'financial' or role == 'admin':
        return 'customer'
    row = c.execute('SELECT parent FROM users WHERE name = ?', (name,)).fetchone()
    if row and row['parent']:
        return 'subreseller'
    return 'reseller'

def likes_price(c, rk, kind, pack):
    v = likes_setting(c, 'likes_%s_%s_%s' % (kind, rk, pack), 0)
    if v <= 0:
        v = likes_setting(c, 'likes_%s_%s' % (kind, pack), 0)
    return money(v)

def likes_pdf(lines):
    def esc(t):
        return str(t).encode('latin-1', 'replace').decode('latin-1').replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
    body_lines = ['BT', '/F1 12 Tf', '16 TL', '50 790 Td']
    for ln in lines:
        body_lines.append('(' + esc(ln) + ') Tj T*')
    body_lines.append('ET')
    stream = '\n'.join(body_lines).encode('latin-1')
    objs = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
        b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    ]
    out = b'%PDF-1.4\n'
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += str(i).encode() + b' 0 obj\n' + o + b'\nendobj\n'
    xref = len(out)
    out += ('xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1)).encode()
    for off in offsets:
        out += ('%010d 00000 n \n' % off).encode()
    out += ('trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF' % (len(objs) + 1, xref)).encode()
    return out

def likes_pdf_build(stream):
    objs = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R /F2 6 0 R /F3 7 0 R >> /ExtGState << /G1 8 0 R /G2 9 0 R /G0 10 0 R >> >> >>',
        b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold >>',
        b'<< /Type /ExtGState /ca 0.22 /CA 0.22 >>',
        b'<< /Type /ExtGState /ca 0.5 /CA 0.5 >>',
        b'<< /Type /ExtGState /ca 1 /CA 1 >>',
    ]
    out = b'%PDF-1.4\n'
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += str(i).encode() + b' 0 obj\n' + o + b'\nendobj\n'
    xref = len(out)
    out += ('xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1)).encode()
    for off in offsets:
        out += ('%010d 00000 n \n' % off).encode()
    out += ('trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF' % (len(objs) + 1, xref)).encode()
    return out

RECEIPT_TEMPLATE_B64 = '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'

def likes_receipt_fields(o):
    def clip(t, n=36):
        t = '-' if t is None or t == '' else str(t)
        return t if len(t) <= n else t[:n - 3] + '...'
    if o['kind'] == 'subscribe':
        before = '-'
        after = '-'
        given = 'Subscription %s/day x %s days' % (o['pack'], o['days'])
    else:
        before = str(o['likes_before']) if o['likes_before'] is not None else '-'
        after = str(o['likes_after']) if o['likes_after'] is not None else '-'
        given = '+%s likes given' % (o['likes_given'] if o['likes_given'] is not None else 0)
    items = [
        (clip(o['id'], 16), (170, 310, 590, 365), 'left', 44, '#ffffff'),
        (clip(o['created'], 20), (178, 485, 440, 522), 'left', 24, '#ffffff'),
        (clip(str(o['user']) + ' (' + str(o['seller_role']) + ')', 26), (684, 485, 990, 522), 'left', 22, '#ffffff'),
        (clip(before, 6), (190, 680, 390, 775), 'center', 80, '#ffffff'),
        (clip(after, 6), (752, 680, 952, 775), 'center', 80, '#33f273'),
        (clip(given, 30), (486, 822, 656, 850), 'center', 18, '#ffffff'),
        (clip(o['user'], 20), (486, 962, 650, 998), 'left', 22, '#ffffff'),
        (clip(o['server'], 20), (486, 1018, 650, 1050), 'left', 22, '#ffffff'),
        (clip(o['uid'], 14), (486, 1070, 655, 1102), 'left', 22, '#ffffff'),
        (clip(o['nickname'] or 'Player', 16), (486, 1120, 650, 1152), 'left', 22, '#ffffff'),
    ]
    out = []
    for value, box, align, max_pt, color in items:
        x0, y0, x1, y1 = box
        size = max_pt
        while size > 6 and len(value) * 0.56 * (size / 0.75) > (x1 - x0):
            size -= 0.5
        out.append({'value': value, 'box': box, 'align': align, 'px': size / 0.75, 'color': color})
    return out

def pdf_safe_text(v):
    import unicodedata
    if v is None:
        return '-'
    t = unicodedata.normalize('NFKD', str(v))
    t = ''.join(ch for ch in t if ord(ch) < 128 and (ch.isalnum() or ch in ' .,-_@+:/()#'))
    t = ' '.join(t.split())
    return t or 'Player'

def likes_receipt_pdf_bytes(o, website=''):
    import base64
    jpeg = base64.b64decode(RECEIPT_TEMPLATE_B64)
    W_PX, H_PX, S = 1086, 1448, 0.75
    def esc(t):
        return str(t).encode('latin-1', 'replace').decode('latin-1').replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
    ops = ['q %.3f 0 0 %.3f 0 0 cm /Im1 Do Q' % (W_PX * S, H_PX * S)]
    for f in likes_receipt_fields(o):
        x0, y0, x1, y1 = f['box']
        em = f['px']
        baseline = (y0 + y1) / 2.0 + 0.36 * em
        x = x0 if f['align'] == 'left' else (x0 + x1) / 2.0 - len(f['value']) * 0.56 * em / 2.0
        r, g, b = [int(f['color'][i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
        ops.append('BT /F2 %.1f Tf %.3f %.3f %.3f rg %.2f %.2f Td (%s) Tj ET' % (
            em * S, r, g, b, x * S, (H_PX - baseline) * S, esc(pdf_safe_text(f['value']))))
    content = '\n'.join(ops).encode('latin-1', 'replace')
    objs = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Resources << /XObject << /Im1 4 0 R >> /Font << /F2 5 0 R >> >> /Contents 6 0 R >>' % (W_PX * S, H_PX * S),
        b'<< /Type /XObject /Subtype /Image /Width ' + str(W_PX).encode() + b' /Height ' + str(H_PX).encode() + b' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ' + str(len(jpeg)).encode() + b' >>\nstream\n' + jpeg + b'\nendstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>',
        b'<< /Length ' + str(len(content)).encode() + b' >>\nstream\n' + content + b'\nendstream',
    ]
    out = b'%PDF-1.4\n'
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += str(i).encode() + b' 0 obj\n' + body + b'\nendobj\n'
    xref = len(out)
    out += ('xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1)).encode()
    for off in offsets:
        out += ('%010d 00000 n \n' % off).encode()
    out += ('trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF' % (len(objs) + 1, xref)).encode()
    return out

@app.route('/api/likes/invoice/<order_id>/html')
def likes_invoice_html(order_id):
    import html as _html
    u, err = need()
    if err:
        return err
    if product_blocked(u, 'likes'):
        return jsonify({'error': 'This product is not available for your account.'}), 403
    with tx() as c:
        r = c.execute('SELECT * FROM likes_orders WHERE id = ?', (order_id,)).fetchone()
    if not r or (u['role'] != 'admin' and r['user'] != u['name']):
        return jsonify({'error': 'Order not found.'}), 404
    o = likes_order_dict(r)
    spans = []
    for f in likes_receipt_fields(o):
        x0, y0, x1, y1 = f['box']
        justify = 'flex-start' if f['align'] == 'left' else 'center'
        spans.append(
            '<div class="v" style="left:%.3f%%;top:%.3f%%;width:%.3f%%;height:%.3f%%;justify-content:%s;color:%s;font-size:%.3fcqw">%s</div>' % (
                x0 / 1086 * 100, y0 / 1448 * 100, (x1 - x0) / 1086 * 100, (y1 - y0) / 1448 * 100,
                justify, f['color'], f['px'] / 1086 * 100, _html.escape(f['value'])))
    page = ('<!doctype html><html><head><meta charset="utf-8"><title>Receipt ' + _html.escape(o['id']) + '</title>'
            '<style>'
            'body{margin:0;background:#0a0612;display:flex;flex-direction:column;align-items:center;padding:16px;font-family:Helvetica,Arial,sans-serif}'
            '.wrap{position:relative;width:min(100%,1086px);container-type:inline-size}'
            '.wrap img{width:100%;display:block}'
            '.v{position:absolute;display:flex;align-items:center;font-weight:700;white-space:nowrap;overflow:hidden}'
            '.btn{margin:14px;background:#7c3aed;color:#fff;border:0;border-radius:10px;padding:11px 20px;font-weight:700;cursor:pointer}'
            '@media print{body{background:#fff;padding:0}.btn{display:none}}'
            '</style></head><body>'
            '<div class="wrap"><img alt="Receipt" src="data:image/jpeg;base64,' + RECEIPT_TEMPLATE_B64 + '">'
            + ''.join(spans) + '</div>'
            '<button class="btn" onclick="window.print()">Print / Save as PDF</button>'
            '</body></html>')
    return Response(page, mimetype='text/html')

def likes_rate_check(name, seconds=10):
    now = time.time()
    with LIKES_GUARD:
        last = LIKES_LAST_ACTION.get(name, 0)
        if now - last < seconds:
            return int(seconds - (now - last)) + 1
        LIKES_LAST_ACTION[name] = now
    return 0

def likes_cached(path, params=None):
    key = (path, tuple(sorted((params or {}).items())))
    hit = LIKES_CACHE.get(key)
    if hit and time.time() - hit[0] < LIKES_CACHE_SECONDS:
        return hit[1], hit[2]
    data, err = likes_request(path, params)
    if not err:
        LIKES_CACHE[key] = (time.time(), data, err)
    return data, err

def likes_sub_durations(c):
    r = c.execute("SELECT value FROM settings WHERE key = 'likes_sub_durations'").fetchone()
    try:
        data = json.loads(r['value']) if r and r['value'] else {}
    except Exception:
        data = {}
    return {str(k): v for k, v in data.items() if str(k).isdigit() and isinstance(v, dict)}

def likes_dur_label(days):
    return '1 day' if days == 1 else '%d days' % days

def admin_length_rows(c):
    rows = []
    for k, entry in sorted(likes_sub_durations(c).items(), key=lambda kv: int(kv[0])):
        if 'customer' in entry or 'reseller' in entry:
            for pk in ('100', '200'):
                rows.append({'days': int(k), 'pack': pk, 'customer': money(entry.get('customer') or 0), 'reseller': money(entry.get('reseller') or 0)})
        else:
            for pk in ('100', '200'):
                if pk in entry and isinstance(entry[pk], dict):
                    rows.append({'days': int(k), 'pack': pk, 'customer': money(entry[pk].get('customer') or 0), 'reseller': money(entry[pk].get('reseller') or 0)})
    return rows

def admin_length_price(c, days, pack, rk):
    for row in admin_length_rows(c):
        if row['days'] == days and row['pack'] == pack:
            return money(row[rk])
    return 0.0

def admin_one_time_price(c, pack, rk):
    return money(likes_setting(c, 'likes_price_%s_%s' % (rk, pack), 0))

def sub_override(c, name, days, pack):
    r = c.execute('SELECT amount FROM prices WHERE reseller = ? AND product = ? AND duration = ?',
                  (name, 'likes-' + pack, likes_dur_label(days))).fetchone()
    return money(r['amount']) if r else 0.0

def parent_of(c, name):
    r = c.execute('SELECT parent FROM users WHERE name = ?', (name,)).fetchone()
    return (r['parent'] or '') if r else ''

def indiv_price(c, name, product, duration):
    r = c.execute('SELECT amount FROM prices WHERE reseller = ? AND product = ? AND duration = ?',
                  (name, product, duration)).fetchone()
    return money(r['amount']) if r else None

def likes_reseller_cost(c, days, pack):
    return admin_one_time_price(c, pack, 'reseller') if days == 1 else admin_length_price(c, days, pack, 'reseller')

def likes_price_for(c, name, role_key, pack, days, use_individual=True):
    if use_individual and name:
        ind = indiv_price(c, name, 'indiv-likes-' + pack, likes_dur_label(days))
        if ind is not None and ind > 0:
            return ind
    if role_key in ('customer', 'reseller'):
        return admin_one_time_price(c, pack, role_key) if days == 1 else admin_length_price(c, days, pack, role_key)
    return sub_override(c, name, days, pack)

def likes_single_flight(fn):
    import functools
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        u, err = need()
        if err:
            return err
        with LIKES_GUARD:
            if u['name'] in LIKES_INFLIGHT:
                return jsonify({'error': 'Your last purchase is still being processed. Please wait.'}), 429
            LIKES_INFLIGHT.add(u['name'])
        try:
            return fn(*args, **kwargs)
        finally:
            with LIKES_GUARD:
                LIKES_INFLIGHT.discard(u['name'])
    return wrapper

def hidden_products_for(name):
    with tx() as c:
        row = c.execute('SELECT hidden_products FROM users WHERE name = ?', (name,)).fetchone()
    return [x for x in ((row['hidden_products'] if row else '') or '').split(',') if x]

def product_off_c(c, key):
    r = c.execute("SELECT value FROM settings WHERE key = ?", ('product_off_' + key,)).fetchone()
    return bool(r and r['value'] == '1')

def product_globally_off(key):
    with tx() as c:
        return product_off_c(c, key)

def account_is_sub(name):
    with tx() as c:
        r = c.execute('SELECT parent FROM users WHERE name = ?', (name,)).fetchone()
    return bool(r and r['parent'])

def product_blocked(u, key):
    if u['role'] == 'admin':
        return False
    if product_globally_off(key):
        return True
    if key != 'likes' and account_is_sub(u['name']):
        return True
    return key in hidden_products_for(u['name'])

def subscription_delivered(o):
    """Likes delivered to this UID since the subscription started (from the API statistics)."""
    start = str(o['created'])[:10]
    days_since = max(1, (now_sl().date() - datetime.strptime(start, '%Y-%m-%d').date()).days + 1)
    stats, err = likes_request('/uid-stats', {'uid': o['uid'], 'days': min(30, days_since)})
    if err or not isinstance(stats, dict):
        return None
    data = stats.get('data') if isinstance(stats.get('data'), dict) else {}
    total = 0
    for d in (data.get('daily') or []):
        if isinstance(d, dict) and str(d.get('date') or '')[:10] >= start:
            total += int(d.get('likes') or 0)
    return total

def finish_subscription(o, delivered, status):
    with tx() as c:
        c.execute('UPDATE likes_orders SET status = ?, likes_given = ? WHERE id = ?', (status, delivered, o['id']))
        c.commit()
    if status == 'completed':
        likes_request('/subscribe/cancel', {'uid': o['uid']})
        target = int(o['pack']) * int(o['days'])
        try:
            discord_send('orders', '✅ Subscription done', [('👤 Seller', o['user']), ('🆔 UID', o['uid']),
                         ('📦 Subscription', str(o['pack']) + ' likes per day · ' + str(o['days']) + ' days'),
                         ('📊 Delivered', str(delivered) + ' of ' + str(target) + ' likes'), ('🧾 Order ID', o['id'])], 'green')
        except Exception:
            pass
        notify_user(o['user'], 'Subscription done', 'All ' + str(target) + ' likes for UID ' + o['uid'] + ' have been delivered.')

def check_subscriptions():
    with tx() as c:
        rows = [likes_order_dict(r) for r in c.execute(
            "SELECT * FROM likes_orders WHERE kind = 'subscribe' AND status = 'active'").fetchall()]
    if not rows:
        return
    active_data, _e = likes_request('/subscriptions', {'active_only': 'true'})
    api_list = active_data.get('data') if isinstance(active_data, dict) else None
    if isinstance(api_list, dict):
        api_list = api_list.get('subscriptions') or api_list.get('items') or []
    api_uids = set(str(x.get('target_uid') or x.get('uid') or '') for x in (api_list or []) if isinstance(x, dict))
    for o in rows:
        target = int(o['pack']) * int(o['days'])
        delivered = subscription_delivered(o)
        if delivered is None:
            continue
        if delivered >= target:
            finish_subscription(o, delivered, 'completed')
        elif isinstance(active_data, dict) and o['uid'] not in api_uids:
            finish_subscription(o, delivered, 'ended')
        else:
            with tx() as c:
                c.execute('UPDATE likes_orders SET likes_given = ? WHERE id = ?', (delivered, o['id']))
                c.commit()

def expire_subscriptions_by_time():
    now_txt = now_sl().strftime('%Y-%m-%d %H:%M')
    with tx() as c:
        rows = [likes_order_dict(r) for r in c.execute(
            "SELECT * FROM likes_orders WHERE kind = 'subscribe' AND status = 'active' AND end_at IS NOT NULL AND end_at != '' AND end_at <= ?",
            (now_txt,)).fetchall()]
    for o in rows:
        delivered = o.get('likes_given') or 0
        target = int(o['pack']) * int(o['days'])
        finish_subscription(o, delivered, 'completed' if delivered >= target else 'ended')

def subscriptions_loop(interval=300):
    import time
    while True:
        time.sleep(interval)
        try:
            expire_subscriptions_by_time()
            check_subscriptions()
        except Exception:
            pass

def personal_hook_send(url, title, fields, color=0x8B5CF6):
    import threading, json, urllib.request
    def run():
        try:
            payload = {'username': 'Dashboard', 'embeds': [{
                'title': str(title)[:250], 'color': color,
                'fields': [{'name': str(k)[:250], 'value': (str(v) or '-')[:1000], 'inline': True} for k, v in fields][:20],
                'timestamp': now_sl().isoformat()}]}
            req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'),
                                         headers={'Content-Type': 'application/json', 'User-Agent': 'dashboard'}, method='POST')
            urllib.request.urlopen(req, timeout=8).read()
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()

def personal_notify_c(c, name, title, fields, color=0x8B5CF6):
    r = c.execute('SELECT webhook FROM users WHERE name = ?', (name,)).fetchone()
    if r and r['webhook']:
        personal_hook_send(r['webhook'], title, fields, color)

def personal_notify(name, title, fields, color=0x8B5CF6):
    with tx() as c:
        personal_notify_c(c, name, title, fields, color)

def usd_both(v):
    v = money(v)
    return '$%.2f (Rs %s)' % (v, format(round(v * USD_LKR_RATE, 2), ',.2f'))

def sub_margin_credit(c, name, rk, pack, days, paid, note):
    if rk != 'subreseller':
        return 0.0, 0.0, ''
    parent = parent_of(c, name)
    if not parent:
        return 0.0, 0.0, ''
    cost = likes_reseller_cost(c, days, pack)
    margin = money(max(0.0, paid - cost))
    if margin > 0:
        c.execute('UPDATE users SET coins = coins + ? WHERE name = ?', (margin, parent))
        record_tx(c, parent, 'margin', margin, name, note=note, admin_share=0, margin=margin, counterparty=name)
    return money(cost), margin, parent

def likes_seller_role(c, name, role):
    if role == 'admin':
        return 'Admin'
    row = c.execute('SELECT parent FROM users WHERE name = ?', (name,)).fetchone()
    return 'Sub-reseller' if row and row['parent'] else ('Reseller' if role == 'reseller' else 'Customer')

def likes_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None

def likes_order_dict(r):
    return {k: r[k] for k in r.keys()}

@app.route('/api/likes/buy', methods=['POST'])
@likes_single_flight
def likes_buy():
    u, err = need()
    if err:
        return err
    if product_blocked(u, 'likes'):
        return jsonify({'error': 'This product is not available for your account.'}), 403
    d = body()
    uid = str(d.get('uid') or '').strip()
    pack = str(d.get('pack') or '100')
    server = 'BD'
    if not re.fullmatch(r'\d{7,15}', uid):
        return jsonify({'error': 'Player UID must be 7 to 15 digits.'}), 400
    if pack not in ('100', '200'):
        return jsonify({'error': 'Choose 100 or 200 likes.'}), 400
    with tx() as c:
        rk = likes_role_key(c, u['name'], u['role'])
        price = likes_price_for(c, u['name'], rk, pack, 1)
        if price <= 0:
            return jsonify({'error': 'The admin has not set a price for this pack yet.'}), 400
        me = c.execute('SELECT * FROM users WHERE name = ?', (u['name'],)).fetchone()
        if money(me['coins']) < price:
            return jsonify({'error': 'Insufficient balance.'}), 400
        role_label = likes_seller_role(c, u['name'], u['role'])
    path = '/like' if pack == '100' else '/like200'
    data, perr = likes_request(path, {'uid': uid})
    if perr:
        return jsonify({'error': perr}), 503
    res = data.get('data') if isinstance(data, dict) and isinstance(data.get('data'), dict) else {}
    if not (isinstance(data, dict) and data.get('success') and res.get('status') == 1):
        msg = (data.get('error') if isinstance(data, dict) else None) or 'No likes were given. You were not charged.'
        return jsonify({'error': str(msg)}), 400
    before = likes_int(res.get('LikesbeforeCommand'))
    after = likes_int(res.get('LikesafterCommand'))
    given = likes_int(res.get('LikesGivenByAPI'))
    order_id = 'LK' + uuid.uuid4().hex[:10].upper()
    with tx() as c:
        bal_before = money(c.execute('SELECT coins FROM users WHERE name = ?', (u['name'],)).fetchone()['coins'])
        c.execute('UPDATE users SET coins = coins - ? WHERE name = ?', (price, u['name']))
        sub_cost, sub_margin, sub_parent = sub_margin_credit(c, u['name'], rk, pack, 1, price, 'Like subseller margin: ' + u['name'])
        record_tx(c, u['name'], 'likes', -price, u['name'], note='Likes ' + pack + ' for ' + uid, admin_share=sub_cost, margin=sub_margin, counterparty=sub_parent)
        c.execute('INSERT INTO likes_orders(id,created,user,seller_role,uid,nickname,server,kind,pack,days,likes_before,likes_after,likes_given,charged,status,note) '
                  'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (order_id, sl_stamp(), u['name'], role_label, uid, str(res.get('PlayerNickname') or ''), str(res.get('server_name') or server),
                   'likes', pack, None, before, after, given, price, 'delivered', ''))
        c.execute('UPDATE likes_orders SET balance_before = ?, balance_after = ?, raw = ?, region = ?, requested_by = ? WHERE id = ?',
                  (bal_before, money(bal_before - price), json.dumps(data, default=str), str(res.get('server_name') or ''),
                   u['name'], order_id))
        c.commit()
    try:
        discord_send('orders', '💜 Likes sent', [('👤 Seller', u['name']), ('🎮 Player', str(res.get('PlayerNickname') or '-')),
                     ('🆔 UID', uid), ('📦 Pack', pack + ' likes'), ('🧾 Order ID', order_id),
                     ('📊 Before → After', str(before) + ' → ' + str(after)), ('🌍 Region', str(res.get('server_name') or '-')),
                     ('💵 Charged', lkr(price))], 'purple')
    except Exception:
        pass
    personal_notify(u['name'], 'Likes purchased', [('UID', uid), ('Likes', str(pack) + ' likes'), ('Order ID', order_id), ('Likes after', str(after))], 0x22C55E)
    notify_user(u['name'], 'Likes added', str(pack) + ' likes were added to UID ' + uid + '.')
    backup_after_purchase()
    return jsonify({'ok': True, 'order_id': order_id, 'likes_before': before, 'likes_after': after, 'likes_given': given, 'nickname': str(res.get('PlayerNickname') or '')})

@app.route('/api/likes/subscribe', methods=['POST'])
@likes_single_flight
def likes_subscribe():
    u, err = need()
    if err:
        return err
    if product_blocked(u, 'likes'):
        return jsonify({'error': 'This product is not available for your account.'}), 403
    d = body()
    uid = str(d.get('uid') or '').strip()
    pack = str(d.get('pack') or '100')
    days = likes_int(d.get('days'))
    server = 'BD'
    if not re.fullmatch(r'\d{7,15}', uid):
        return jsonify({'error': 'Player UID must be 7 to 15 digits.'}), 400
    if pack not in ('100', '200'):
        return jsonify({'error': 'Choose 100 or 200 likes per day.'}), 400
    if days is None or days < 1 or days > 365:
        return jsonify({'error': 'Days must be between 1 and 365.'}), 400
    with tx() as c:
        rk = likes_role_key(c, u['name'], u['role'])
        total = likes_price_for(c, u['name'], rk, pack, days)
        if total <= 0:
            return jsonify({'error': 'The admin has not set a price for this subscription length yet.'}), 400
        me = c.execute('SELECT * FROM users WHERE name = ?', (u['name'],)).fetchone()
        if money(me['coins']) < total:
            return jsonify({'error': 'Insufficient balance.'}), 400
        role_label = likes_seller_role(c, u['name'], u['role'])
    data, perr = likes_request('/subscribe', {'uid': uid, 'days': days, 'likes': pack})
    if perr:
        return jsonify({'error': perr}), 503
    if not (isinstance(data, dict) and data.get('success')):
        msg = (data.get('error') if isinstance(data, dict) else None) or 'The subscription was not created. You were not charged.'
        return jsonify({'error': str(msg)}), 400
    res = data.get('data') if isinstance(data.get('data'), dict) else {}
    order_id = 'LK' + uuid.uuid4().hex[:10].upper()
    with tx() as c:
        bal_before = money(c.execute('SELECT coins FROM users WHERE name = ?', (u['name'],)).fetchone()['coins'])
        c.execute('UPDATE users SET coins = coins - ? WHERE name = ?', (total, u['name']))
        sub_cost, sub_margin, sub_parent = sub_margin_credit(c, u['name'], rk, pack, days, total, 'Like subseller margin: ' + u['name'])
        record_tx(c, u['name'], 'likes', -total, u['name'], note='Subscription ' + pack + '/day x ' + str(days) + ' days for ' + uid, admin_share=sub_cost, margin=sub_margin, counterparty=sub_parent)
        c.execute('INSERT INTO likes_orders(id,created,user,seller_role,uid,nickname,server,kind,pack,days,likes_before,likes_after,likes_given,charged,status,note) '
                  'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (order_id, sl_stamp(), u['name'], role_label, uid, '', 'Auto (by UID)', 'subscribe', pack, days,
                   None, None, None, total, 'active', str(res.get('message') or '')[:200]))
        end_at = (now_sl() + timedelta(days=days)).strftime('%Y-%m-%d %H:%M')
        c.execute('UPDATE likes_orders SET balance_before = ?, balance_after = ?, raw = ?, upstream_id = ?, region = ?, '
                  'end_at = ?, days_remaining = ?, requested_by = ? WHERE id = ?',
                  (bal_before, money(bal_before - total), json.dumps(data, default=str), str(res.get('id') or ''),
                   'Auto (by UID)', end_at, days, u['name'], order_id))
        c.commit()
    try:
        discord_send('orders', '📅 Likes subscription started', [('👤 Seller', u['name']), ('🆔 UID', uid),
                     ('📦 Per day', pack + ' likes'), ('⏳ Days', str(days)), ('🧾 Order ID', order_id),
                     ('💵 Charged', lkr(total))], 'purple')
    except Exception:
        pass
    personal_notify(u['name'], 'Likes subscription started', [('UID', uid), ('Per day', str(pack) + ' likes'), ('Days', str(days)), ('Total', str(int(pack) * days) + ' likes'), ('Order ID', order_id)], 0x22C55E)
    notify_user(u['name'], 'Likes subscription started', str(pack) + ' likes per day for ' + str(days) + ' days on UID ' + uid + '.')
    LIKES_CACHE.clear()
    backup_after_purchase()
    return jsonify({'ok': True, 'order_id': order_id, 'total_likes': int(pack) * days})

@app.route('/api/likes/check-id')
def likes_check_id():
    u, err = need()
    if err:
        return err
    if product_blocked(u, 'likes'):
        return jsonify({'error': 'This product is not available for your account.'}), 403
    uid = str(request.args.get('uid') or '').strip()
    if not re.fullmatch(r'\d{7,15}', uid):
        return jsonify({'error': 'Player UID must be 7 to 15 digits.'}), 400
    data, perr = likes_request('/check-id', {'uid': uid})
    if perr:
        return jsonify({'error': perr}), 503
    if not (isinstance(data, dict) and data.get('success')):
        return jsonify({'error': str((data or {}).get('error') or 'Could not check this ID.')}), 400
    return jsonify({'info': data.get('data') or {}})

@app.route('/api/likes/uid-stats')
def likes_uid_stats():
    u, err = need()
    if err:
        return err
    if product_blocked(u, 'likes'):
        return jsonify({'error': 'This product is not available for your account.'}), 403
    uid = str(request.args.get('uid') or '').strip()
    if not re.fullmatch(r'\d{7,15}', uid):
        return jsonify({'error': 'Player UID must be 7 to 15 digits.'}), 400
    days = likes_int(request.args.get('days')) or 30
    days = max(1, min(30, days))
    data, perr = likes_request('/uid-stats', {'uid': uid, 'days': days})
    if perr:
        return jsonify({'error': perr}), 503
    if not (isinstance(data, dict) and data.get('success')):
        return jsonify({'error': str((data or {}).get('error') or 'Could not load history.')}), 400
    return jsonify({'stats': data.get('data') or {}})

@app.route('/api/likes/meta')
def likes_meta():
    u, err = need()
    if err:
        return err
    if product_blocked(u, 'likes'):
        return jsonify({'error': 'This product is not available for your account.'}), 403
    with tx() as c:
        rk = likes_role_key(c, u['name'], u['role'])
        servers = likes_server_list(c)
        prices = {pk: likes_price(c, rk, 'price', pk) for pk in ('100', '200')}
        sub_prices = {pk: likes_price(c, rk, 'sub_price', pk) for pk in ('100', '200')}
        prices = {pk: likes_price_for(c, u['name'], rk, pk, 1) for pk in ('100', '200')}
        sub_durations = []
        for row in admin_length_rows(c):
            pr = likes_price_for(c, u['name'], rk, row['pack'], row['days'])
            if pr > 0:
                sub_durations.append({'days': row['days'], 'pack': row['pack'], 'price': pr})
    return jsonify({'servers': servers, 'role': rk, 'prices': prices, 'sub_prices': sub_prices, 'sub_durations': sub_durations})

@app.route('/api/likes/cancel', methods=['POST'])
def likes_cancel():
    u, err = need()
    if err:
        return err
    if product_blocked(u, 'likes'):
        return jsonify({'error': 'This product is not available for your account.'}), 403
    wait = likes_rate_check(u['name'])
    if wait:
        return jsonify({'error': 'Please wait ' + str(wait) + ' seconds before the next request.'}), 429
    d_cancel = body()
    uid = str(d_cancel.get('uid') or '').strip()
    oid = str(d_cancel.get('order_id') or '').strip()
    if not uid and oid:
        with tx() as c:
            found = c.execute("SELECT uid FROM likes_orders WHERE id = ? AND kind = 'subscribe'", (oid,)).fetchone()
        if found:
            uid = found['uid']
    if not re.fullmatch(r'\d{7,15}', uid):
        return jsonify({'error': 'Player UID must be 7 to 15 digits.'}), 400
    with tx() as c:
        owned = c.execute("SELECT 1 FROM likes_orders WHERE uid = ? AND kind = 'subscribe' AND status = 'active' AND (user = ? OR ? = 'admin')",
                          (uid, u['name'], u['role'])).fetchone()
    if not owned:
        return jsonify({'error': 'No active subscription found for this UID.'}), 404
    data, perr = likes_request('/subscribe/cancel', {'uid': uid})
    if perr:
        return jsonify({'error': perr}), 503
    if not (isinstance(data, dict) and data.get('success')):
        return jsonify({'error': str((data or {}).get('error') or 'Could not cancel the subscription.')}), 400
    with tx() as c:
        c.execute("UPDATE likes_orders SET status = 'cancelled' WHERE uid = ? AND kind = 'subscribe' AND status = 'active'", (uid,))
        c.commit()
    try:
        discord_send('orders', '⛔ Likes subscription cancelled', [('👤 By', u['name']), ('🆔 UID', uid)], 'amber')
    except Exception:
        pass
    LIKES_CACHE.clear()
    return jsonify({'ok': True})

@app.route('/api/likes/subscriptions')
def likes_subscriptions_detail():
    u, err = need()
    if err:
        return err
    if product_blocked(u, 'likes'):
        return jsonify({'error': 'This product is not available for your account.'}), 403
    with tx() as c:
        if u['role'] == 'admin':
            rows = c.execute("SELECT * FROM likes_orders WHERE kind = 'subscribe' AND status = 'active' ORDER BY created DESC").fetchall()
        else:
            rows = c.execute("SELECT * FROM likes_orders WHERE kind = 'subscribe' AND status = 'active' AND user = ? ORDER BY created DESC",
                             (u['name'],)).fetchall()
        ours = [likes_order_dict(r) for r in rows]
    upstream, perr = likes_cached('/subscriptions', {'active_only': 'true'})
    data = upstream.get('data') if isinstance(upstream, dict) else None
    if isinstance(data, dict):
        data = data.get('subscriptions') or data.get('items') or []
    if not isinstance(data, list):
        data = []
    by_uid = {}
    for it in data:
        if isinstance(it, dict):
            by_uid[str(it.get('target_uid') or it.get('uid') or '')] = it
    try:
        expire_subscriptions_by_time()
    except Exception:
        pass
    with tx() as c:
        ours = [likes_order_dict(r) for r in c.execute("SELECT * FROM likes_orders WHERE kind = 'subscribe' AND status = 'active' AND user = ? ORDER BY created DESC", (u['name'],)).fetchall()] if u['role'] != 'admin' else [likes_order_dict(r) for r in c.execute("SELECT * FROM likes_orders WHERE kind = 'subscribe' AND status = 'active' ORDER BY created DESC").fetchall()]
    items = []
    for o in ours:
        days_left = None
        if o.get('end_at'):
            try:
                end = datetime.strptime(o['end_at'], '%Y-%m-%d %H:%M').replace(tzinfo=SL_TZ)
                secs = (end - now_sl()).total_seconds()
                days_left = max(0, int((secs + 86399) // 86400))
            except (TypeError, ValueError):
                days_left = None
        stats, _serr = likes_cached('/uid-stats', {'uid': o['uid'], 'days': min(30, max(1, int(o['days'] or 30)))})
        sdata = stats.get('data') if isinstance(stats, dict) and isinstance(stats.get('data'), dict) else {}
        delivered = sdata.get('total_likes')
        if delivered is None:
            delivered = sum(int(d.get('likes') or 0) for d in (sdata.get('daily') or []) if isinstance(d, dict))
        items.append({'order': o, 'api': by_uid.get(o['uid']), 'days_left': days_left, 'likes_delivered': delivered})
    return jsonify({'subscriptions': items, 'api_error': perr})

@app.route('/api/likes/receipt/<order_id>/pdf')
def likes_receipt_pdf(order_id):
    u, err = need()
    if err:
        return err
    if product_blocked(u, 'likes'):
        return jsonify({'error': 'This product is not available for your account.'}), 403
    with tx() as c:
        r = c.execute('SELECT * FROM likes_orders WHERE id = ?', (order_id,)).fetchone()
    if not r or (u['role'] != 'admin' and r['user'] != u['name']):
        return jsonify({'error': 'Order not found.'}), 404
    o = likes_order_dict(r)
    if o['kind'] == 'subscribe':
        service = 'Subscription: ' + str(o['pack']) + ' likes per day for ' + str(o['days']) + ' days'
    else:
        service = str(o['pack']) + ' likes'
    pdf = likes_receipt_pdf_bytes(o, request.host_url.rstrip('/'))
    return Response(pdf, mimetype='application/pdf',
                    headers={'Content-Disposition': 'attachment; filename="receipt-' + o['id'] + '.pdf"'})

@app.route('/api/likes/orders')
def likes_orders_list():
    u, err = need()
    if err:
        return err
    if product_blocked(u, 'likes'):
        return jsonify({'error': 'This product is not available for your account.'}), 403
    day = str(request.args.get('day') or '')
    with tx() as c:
        if u['role'] == 'admin':
            if day:
                rows = c.execute('SELECT * FROM likes_orders WHERE substr(created,1,10) = ? ORDER BY created DESC', (day,)).fetchall()
            else:
                rows = c.execute('SELECT * FROM likes_orders ORDER BY created DESC LIMIT 300').fetchall()
        else:
            rows = c.execute('SELECT * FROM likes_orders WHERE user = ? ORDER BY created DESC LIMIT 300', (u['name'],)).fetchall()
    return jsonify({'orders': [likes_order_dict(r) for r in rows]})

@app.route('/api/likes/order/<order_id>')
def likes_order_detail(order_id):
    u, err = need()
    if err:
        return err
    if product_blocked(u, 'likes'):
        return jsonify({'error': 'This product is not available for your account.'}), 403
    with tx() as c:
        r = c.execute('SELECT * FROM likes_orders WHERE id = ?', (order_id,)).fetchone()
    if not r or (u['role'] != 'admin' and r['user'] != u['name']):
        return jsonify({'error': 'Order not found.'}), 404
    o = likes_order_dict(r)
    raw = o.get('raw')
    try:
        o['raw'] = json.loads(raw) if raw else None
    except ValueError:
        pass
    return jsonify({'order': o})

@app.route('/api/likes/invoice/<order_id>')
def likes_invoice(order_id):
    u, err = need()
    if err:
        return err
    if product_blocked(u, 'likes'):
        return jsonify({'error': 'This product is not available for your account.'}), 403
    with tx() as c:
        r = c.execute('SELECT * FROM likes_orders WHERE id = ?', (order_id,)).fetchone()
    if not r or (u['role'] != 'admin' and r['user'] != u['name']):
        return jsonify({'error': 'Order not found.'}), 404
    o = likes_order_dict(r)
    if o['kind'] == 'subscribe':
        description = 'Subscription: ' + o['pack'] + ' likes per day for ' + str(o['days']) + ' days (daily at 04:00 BD time)'
    else:
        description = o['pack'] + ' likes'
    invoice = {
        'company': COMPANY_NAME,
        'website': request.host_url.rstrip('/'),
        'invoice_no': o['id'],
        'date': o['created'],
        'seller': o['user'],
        'seller_role': o['seller_role'],
        'server': o['server'],
        'uid': o['uid'],
        'nickname': o['nickname'],
        'description': description,
        'likes_before': o['likes_before'],
        'likes_after': o['likes_after'],
        'likes_given': o['likes_given'],
        'status': o['status'],
    }
    return jsonify({'invoice': invoice})

@app.route('/api/admin/likes')
def admin_likes():
    u, err = need('admin')
    if err:
        return err
    day = str(request.args.get('day') or '') or now_sl().strftime('%Y-%m-%d')
    with tx() as c:
        orders = [likes_order_dict(r) for r in c.execute(
            'SELECT * FROM likes_orders WHERE substr(created,1,10) = ? ORDER BY created DESC', (day,)).fetchall()]
        active = [likes_order_dict(r) for r in c.execute(
            "SELECT * FROM likes_orders WHERE kind = 'subscribe' AND status = 'active' ORDER BY created DESC").fetchall()]
        prices = {}
        for rk in ('customer', 'reseller', 'subreseller'):
            prices[rk] = {'price_100': money(likes_setting(c, 'likes_price_%s_100' % rk)),
                          'price_200': money(likes_setting(c, 'likes_price_%s_200' % rk)),
                          'sub_price_100': money(likes_setting(c, 'likes_sub_price_%s_100' % rk)),
                          'sub_price_200': money(likes_setting(c, 'likes_sub_price_%s_200' % rk))}
        servers = likes_server_list(c)
        sub_durs = admin_length_rows(c)
        active_count = len(active)
    totals = {'orders': sum(1 for o in orders if o['kind'] == 'likes'),
              'likes_given': sum((o['likes_given'] or 0) for o in orders if o['kind'] == 'likes'),
              'charged': money(sum((o['charged'] or 0) for o in orders))}
    members, mem_err = likes_cached('/subscriptions', {'active_only': 'true'})
    usage, usage_err = likes_cached('/status')
    return jsonify({'day': day, 'orders': orders, 'totals': totals, 'active_subscriptions': active,
                    'prices': prices, 'servers': servers, 'active_count': active_count, 'sub_durations': sub_durs,
                    'api_members': (members or {}).get('data') if isinstance(members, dict) else None,
                    'api_members_error': mem_err,
                    'api_status': usage if isinstance(usage, dict) and usage.get('success') else None,
                    'api_status_error': usage_err})

@app.route('/api/admin/likes/prices', methods=['POST'])
def admin_likes_prices():
    u, err = need('admin')
    if err:
        return err
    d = body()
    roles = d.get('roles') if isinstance(d.get('roles'), dict) else {}
    try:
        for rk in ('customer', 'reseller', 'subreseller'):
            row = roles.get(rk) or {}
            pairs = {'price_100': 'price_%s_100' % rk, 'price_200': 'price_%s_200' % rk,
                     'sub_price_100': 'sub_price_%s_100' % rk, 'sub_price_200': 'sub_price_%s_200' % rk}
            for field, key in pairs.items():
                value = money(row.get(field) or 0)
                if value < 0:
                    return jsonify({'error': 'Prices cannot be negative.'}), 400
                set_setting('likes_' + key, value)
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter valid prices.'}), 400
    return jsonify({'ok': True})

@app.route('/api/admin/api-prices/likes', methods=['POST'])
def admin_api_price_likes():
    u, err = need('admin')
    if err:
        return err
    d = body()
    item = str(d.get('item') or '')
    if item not in ('price_100', 'price_200', 'sub_price_100', 'sub_price_200'):
        return jsonify({'error': 'Unknown likes item.'}), 400
    prices = d.get('prices') if isinstance(d.get('prices'), dict) else {}
    kind = 'sub_price' if item.startswith('sub_') else 'price'
    pack = item.split('_')[-1]
    try:
        values = {}
        for rk in ('customer', 'reseller', 'subreseller'):
            if rk in prices:
                v = money(prices[rk])
                if v < 0:
                    return jsonify({'error': 'Prices cannot be negative.'}), 400
                values[rk] = v
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter valid prices.'}), 400
    for rk, v in values.items():
        set_setting('likes_%s_%s_%s' % (kind, rk, pack), v)
    return jsonify({'ok': True})

@app.route('/api/admin/api-prices/glory', methods=['POST'])
def admin_api_price_glory():
    u, err = need('admin')
    if err:
        return err
    d = body()
    rid = str(d.get('region_id') or '').strip()[:80]
    if not rid:
        return jsonify({'error': 'Choose a region.'}), 400
    try:
        pricing = ffglory_request('GET', '/api/pricing')
    except (RuntimeError, ValueError) as exc:
        return jsonify({'error': str(exc)}), 502
    known = {str(r.get('id')) for r in pricing.get('regions', []) if r.get('id')}
    if rid not in known:
        return jsonify({'error': 'Unknown Glory region.'}), 400
    try:
        reseller_price = money(d.get('price_rs') or 0)
        customer_price = money(d.get('customer_price_rs') or 0)
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter valid prices.'}), 400
    if reseller_price < 0 or customer_price < 0:
        return jsonify({'error': 'Prices cannot be negative.'}), 400
    with tx() as c:
        cfg = _glory_store_config(c)
    row = dict(cfg.get(rid, {}))
    row['price_rs'] = reseller_price
    row['customer_price_rs'] = customer_price
    row.setdefault('enabled', True)
    cfg[rid] = row
    set_setting('ffglory_store_config', json.dumps(cfg))
    return jsonify({'ok': True})

@app.route('/api/admin/api-prices/sub-duration', methods=['POST'])
def admin_sub_duration_save():
    u, err = need('admin')
    if err:
        return err
    d = body()
    try:
        days = int(d.get('days'))
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter the number of days.'}), 400
    pack = str(d.get('pack') or '')
    if pack not in ('100', '200'):
        return jsonify({'error': 'Choose 100 or 200 likes per day.'}), 400
    if days < 2 or days > 365:
        return jsonify({'error': 'Days must be between 2 and 365. One day is a one-time purchase.'}), 400
    prices = d.get('prices') if isinstance(d.get('prices'), dict) else {}
    try:
        entry = {'customer': money(prices.get('customer') or 0), 'reseller': money(prices.get('reseller') or 0)}
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter valid prices.'}), 400
    if entry['customer'] < 0 or entry['reseller'] < 0:
        return jsonify({'error': 'Prices cannot be negative.'}), 400
    with tx() as c:
        data = likes_sub_durations(c)
    current = data.get(str(days), {})
    if 'customer' in current or 'reseller' in current:
        current = {}
    current[pack] = entry
    data[str(days)] = current
    set_setting('likes_sub_durations', json.dumps(data))
    return jsonify({'ok': True})

@app.route('/api/admin/api-prices/sub-duration/remove', methods=['POST'])
def admin_sub_duration_remove():
    u, err = need('admin')
    if err:
        return err
    d = body()
    try:
        days = int(d.get('days'))
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter the number of days.'}), 400
    pack = str(d.get('pack') or '')
    with tx() as c:
        data = likes_sub_durations(c)
    current = data.get(str(days), {})
    if 'customer' in current or 'reseller' in current:
        current = {}
    current.pop(pack, None)
    if current:
        data[str(days)] = current
    else:
        data.pop(str(days), None)
    set_setting('likes_sub_durations', json.dumps(data))
    return jsonify({'ok': True})

@app.route('/api/my/likes-prices')
def my_likes_prices():
    if not SUB_RESELLERS_ENABLED:
        return jsonify({'error': 'Sub-resellers are temporarily unavailable.'}), 503
    u, err = need('reseller')
    if err:
        return err
    sub = str(request.args.get('sub') or '').strip()
    with tx() as c:
        me = c.execute('SELECT * FROM users WHERE name = ?', (u['name'],)).fetchone()
        if me['parent']:
            return jsonify({'error': "Sub-resellers don't have sub-reseller access."}), 403
        row = c.execute('SELECT * FROM users WHERE name = ?', (sub,)).fetchone()
        if not row or row['parent'] != me['name']:
            return jsonify({'error': 'Select one of your sub-resellers.'}), 403
        rows = sub_price_rows(c, sub)
    return jsonify({'rows': rows})

@app.route('/api/my/likes-prices', methods=['POST'])
def my_likes_prices_save():
    if not SUB_RESELLERS_ENABLED:
        return jsonify({'error': 'Sub-resellers are temporarily unavailable.'}), 503
    u, err = need('reseller')
    if err:
        return err
    d = body()
    sub = str(d.get('sub') or '').strip()
    pack = str(d.get('pack') or '')
    days = likes_int(d.get('days'))
    if pack not in ('100', '200') or days is None or days < 1:
        return jsonify({'error': 'Choose a valid likes item.'}), 400
    try:
        amount = money(d.get('amount') or 0)
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter a valid price.'}), 400
    with tx() as c:
        me = c.execute('SELECT * FROM users WHERE name = ?', (u['name'],)).fetchone()
        if me['parent']:
            return jsonify({'error': "Sub-resellers don't have sub-reseller access."}), 403
        row = c.execute('SELECT * FROM users WHERE name = ?', (sub,)).fetchone()
        if not row or row['parent'] != me['name']:
            return jsonify({'error': 'Select one of your sub-resellers.'}), 403
        cost = likes_reseller_cost(c, days, pack)
        if cost > 0 and amount < cost:
            return jsonify({'error': 'Price cannot be lower than your cost (' + lkr(cost) + ').'}), 400
        c.execute('INSERT OR REPLACE INTO prices(reseller, product, duration, amount) VALUES(?,?,?,?)',
                  (sub, 'likes-' + pack, likes_dur_label(days), amount))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/admin/individual-prices')
def admin_individual_prices_get():
    u, err = need('admin')
    if err:
        return err
    name = str(request.args.get('name') or '').strip()
    with tx() as c:
        acct = c.execute('SELECT name, role, parent FROM users WHERE name = ?', (name,)).fetchone()
        if not acct:
            return jsonify({'error': 'Account not found.'}), 404
        rk = likes_role_key(c, name, acct['role'])
        rows = []
        for pk in ('100', '200'):
            default = likes_price_for(c, name, rk, pk, 1, use_individual=False)
            rows.append({'kind': 'likes', 'key': '1|' + pk, 'label': pk + ' likes · one-time',
                         'default': default, 'value': indiv_price(c, name, 'indiv-likes-' + pk, '1 day')})
        for lr in admin_length_rows(c):
            default = likes_price_for(c, name, rk, lr['pack'], lr['days'], use_individual=False)
            rows.append({'kind': 'likes', 'key': str(lr['days']) + '|' + lr['pack'],
                         'label': lr['pack'] + ' likes per day · ' + str(lr['days']) + ' days',
                         'default': default, 'value': indiv_price(c, name, 'indiv-likes-' + lr['pack'], likes_dur_label(lr['days']))})
        cfg = _glory_store_config(c)
    try:
        pricing = ffglory_request('GET', '/api/pricing')
        regions = [r for r in pricing.get('regions', []) if r.get('id')]
    except (RuntimeError, ValueError):
        regions = [{'id': k, 'region_name': k} for k in cfg.keys()]
    with tx() as c:
        for r in regions:
            saved = cfg.get(str(r.get('id')), {})
            base = saved.get('customer_price_rs', saved.get('price_rs', 0)) if acct['role'] == 'customer' else saved.get('price_rs', 0)
            rows.append({'kind': 'glory', 'key': str(r.get('id')), 'label': 'Glory · ' + str(r.get('region_name') or r.get('id')),
                         'default': money(base), 'value': indiv_price(c, name, 'indiv-glory', str(r.get('id')))})
    return jsonify({'account': dict(acct), 'rows': rows})

@app.route('/api/admin/individual-prices', methods=['POST'])
def admin_individual_prices_set():
    u, err = need('admin')
    if err:
        return err
    d = body()
    name = str(d.get('name') or '').strip()
    kind = str(d.get('kind') or '')
    key = str(d.get('key') or '')
    amount = d.get('amount')
    if amount is not None and str(amount).strip() != '':
        try:
            amount = money(amount)
        except (TypeError, ValueError):
            return jsonify({'error': 'Enter a valid price.'}), 400
        if amount <= 0:
            return jsonify({'error': 'Enter a price above zero, or leave it blank to use the default.'}), 400
    else:
        amount = None
    if kind == 'likes':
        parts = key.split('|')
        if len(parts) != 2 or parts[1] not in ('100', '200'):
            return jsonify({'error': 'Unknown likes item.'}), 400
        days = 1 if parts[0] == '1' else int(parts[0])
        product, duration = 'indiv-likes-' + parts[1], likes_dur_label(days)
    elif kind == 'glory':
        product, duration = 'indiv-glory', key[:80]
    else:
        return jsonify({'error': 'Unknown item.'}), 400
    with tx() as c:
        if not c.execute('SELECT 1 FROM users WHERE name = ?', (name,)).fetchone():
            return jsonify({'error': 'Account not found.'}), 404
        if amount is None:
            c.execute('DELETE FROM prices WHERE reseller = ? AND product = ? AND duration = ?', (name, product, duration))
        else:
            c.execute('INSERT OR REPLACE INTO prices(reseller, product, duration, amount) VALUES(?,?,?,?)',
                      (name, product, duration, amount))
        c.commit()
    return jsonify({'ok': True})

def notify_user(target, title, text):
    with tx() as c:
        c.execute('INSERT INTO site_notices(id, created, target, title, body) VALUES(?,?,?,?,?)',
                  (uuid.uuid4().hex, sl_stamp(), target, str(title)[:120], str(text)[:400]))
        c.commit()

@app.route('/api/site-notices')
def site_notices_list():
    u, err = need()
    if err:
        return err
    with tx() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT n.id, n.created, n.title, n.body, CASE WHEN r.user IS NULL THEN 0 ELSE 1 END AS is_read "
            "FROM site_notices n LEFT JOIN site_notice_reads r ON r.nid = n.id AND r.user = ? "
            "WHERE n.target = '' OR n.target = ? ORDER BY n.created DESC, n.rowid DESC LIMIT 50", (u['name'], u['name'])).fetchall()]
    unread = sum(1 for x in rows if not x['is_read'])
    return jsonify({'items': rows, 'unread': unread})

@app.route('/api/site-notices/read', methods=['POST'])
def site_notices_read():
    u, err = need()
    if err:
        return err
    ids = body().get('ids')
    with tx() as c:
        if ids is None or ids == 'all':
            c.execute("INSERT OR IGNORE INTO site_notice_reads(user, nid) SELECT ?, id FROM site_notices WHERE target = '' OR target = ?",
                      (u['name'], u['name']))
        elif isinstance(ids, list):
            for nid in ids[:200]:
                c.execute('INSERT OR IGNORE INTO site_notice_reads(user, nid) VALUES(?,?)', (u['name'], str(nid)))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/admin/products', methods=['POST'])
def admin_product_switch():
    u, err = need('admin')
    if err:
        return err
    d = body()
    key = str(d.get('product') or '')
    if key not in ('glory', 'likes', 'keys'):
        return jsonify({'error': 'Unknown product.'}), 400
    on = bool(d.get('enabled'))
    set_setting('product_off_' + key, '0' if on else '1')
    with tx() as c:
        hooks = [r['webhook'] for r in c.execute("SELECT webhook FROM users WHERE webhook != ''").fetchall()]
    for hook in hooks:
        personal_hook_send(hook, 'Site update', [('Product', {'glory': 'Glory FF', 'likes': 'FF Likes', 'keys': 'Generate keys'}[key]), ('Status', 'ON' if on else 'OFF (maintenance)')], 0x22C55E if on else 0xFF3B5C)
    names = {'glory': 'Glory FF', 'likes': 'FF Likes', 'keys': 'Generate keys'}
    if on:
        notify_user('', names[key] + ' is back on', 'You can use ' + names[key] + ' again.')
    else:
        notify_user('', names[key] + ' is turned off', names[key] + ' is not available right now. It will show again when it is turned back on.')
    return jsonify({'ok': True})

@app.route('/api/admin/product-access', methods=['POST'])
def admin_product_access():
    u, err = need('admin')
    if err:
        return err
    d = body()
    name = str(d.get('name') or '').strip()
    products = d.get('products') if isinstance(d.get('products'), dict) else {}
    with tx() as c:
        acct = c.execute('SELECT role FROM users WHERE name = ?', (name,)).fetchone()
    if not acct:
        return jsonify({'error': 'Account not found.'}), 404
    if acct['role'] == 'admin':
        return jsonify({'error': 'Admin accounts always see everything.'}), 400
    hidden = [k for k in ('glory', 'likes', 'keys') if not products.get(k, True)]
    with tx() as c:
        c.execute('UPDATE users SET hidden_products = ? WHERE name = ?', (','.join(hidden), name))
        c.commit()
    return jsonify({'ok': True})

@app.route('/manifest.webmanifest')
def pwa_manifest():
    manifest = {
        'name': 'Reseller Dashboard', 'short_name': 'Dashboard', 'start_url': '/', 'scope': '/',
        'display': 'standalone', 'background_color': '#0b0714', 'theme_color': '#7c3aed',
        'icons': [
            {'src': '/app-icon-192.png', 'sizes': '192x192', 'type': 'image/png', 'purpose': 'any maskable'},
            {'src': '/app-icon-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any maskable'},
        ],
    }
    return Response(json.dumps(manifest), mimetype='application/manifest+json')

@app.route('/sw.js')
def pwa_service_worker():
    js = ("self.addEventListener('install', function(e){ self.skipWaiting(); });"
          "self.addEventListener('activate', function(e){ e.waitUntil(self.clients.claim()); });"
          "self.addEventListener('fetch', function(e){});")
    return Response(js, mimetype='application/javascript', headers={'Service-Worker-Allowed': '/'})

def site_logo_response(default_b64):
    import base64
    with tx() as c:
        r = c.execute("SELECT value FROM settings WHERE key = 'site_logo'").fetchone()
    if r and r['value'] and r['value'].startswith('data:image/'):
        head, _, data = r['value'].partition(',')
        mime = head[5:].split(';')[0] or 'image/png'
        return Response(base64.b64decode(data), mimetype=mime)
    return Response(base64.b64decode(default_b64), mimetype='image/png')

@app.route('/app-icon-192.png')
def pwa_icon_192():
    return site_logo_response(APP_ICON_192_B64)

@app.route('/app-icon-512.png')
def pwa_icon_512():
    return site_logo_response(APP_ICON_512_B64)

@app.route('/api/admin/notify', methods=['POST'])
def admin_send_notice():
    u, err = need('admin')
    if err:
        return err
    d = body()
    target = str(d.get('target') or 'all')
    title = str(d.get('title') or '').strip()[:120]
    text = str(d.get('body') or '').strip()[:400]
    if not title or not text:
        return jsonify({'error': 'Write a title and a message.'}), 400
    with tx() as c:
        if target == 'all':
            c.execute('INSERT INTO site_notices(id, created, target, title, body) VALUES(?,?,?,?,?)',
                      (uuid.uuid4().hex, sl_stamp(), '', title, text))
            sent = 'everyone'
        else:
            if target == 'customers':
                names = [r['name'] for r in c.execute("SELECT name FROM users WHERE role = 'customer'").fetchall()]
            elif target == 'resellers':
                names = [r['name'] for r in c.execute("SELECT name FROM users WHERE role = 'reseller'").fetchall()]
            elif target == 'account':
                name = str(d.get('name') or '').strip()
                if not c.execute('SELECT 1 FROM users WHERE name = ?', (name,)).fetchone():
                    return jsonify({'error': 'Account not found.'}), 404
                names = [name]
            else:
                return jsonify({'error': 'Choose who to send it to.'}), 400
            for n in names:
                c.execute('INSERT INTO site_notices(id, created, target, title, body) VALUES(?,?,?,?,?)',
                          (uuid.uuid4().hex, sl_stamp(), n, title, text))
            sent = len(names)
        c.commit()
    return jsonify({'ok': True, 'sent': sent})

@app.route('/api/admin/logo', methods=['POST'])
def admin_set_logo():
    u, err = need('admin')
    if err:
        return err
    image = str(body().get('image') or '')
    if image == '':
        set_setting('site_logo', '')
        return jsonify({'ok': True})
    if not image.startswith('data:image/png') and not image.startswith('data:image/jpeg') and not image.startswith('data:image/webp'):
        return jsonify({'error': 'Upload a PNG, JPG or WEBP image.'}), 400
    if len(image) > 400000:
        return jsonify({'error': 'The image is too large. Use an image under 300 KB.'}), 400
    set_setting('site_logo', image)
    return jsonify({'ok': True})

APP_ICON_192_B64 = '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'
APP_ICON_512_B64 = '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'

@app.route('/api/admin/export')
def admin_export_members():
    u, err = need('admin')
    if err:
        return err
    scope = str(request.args.get('scope') or 'resellers')
    with tx() as c:
        if scope == 'all':
            rows = c.execute("SELECT name, role, parent, email, coins FROM users WHERE role != 'admin' ORDER BY role, name").fetchall()
        else:
            rows = c.execute("SELECT name, role, parent, email, coins FROM users WHERE role = 'reseller' ORDER BY name").fetchall()
    lines = ['name,role,under,email,balance']
    for r in rows:
        role = 'Sub-reseller' if (r['role'] == 'reseller' and r['parent']) else ('Reseller' if r['role'] == 'reseller' else 'Customer')
        cells = [r['name'], role, r['parent'] or '', r['email'] or '', '%.2f' % money(r['coins'] or 0)]
        lines.append(','.join('"' + str(x).replace('"', '""') + '"' for x in cells))
    fname = 'members-' + scope + '-' + now_sl().strftime('%Y%m%d') + '.csv'
    return Response('\n'.join(lines) + '\n', mimetype='text/csv',
                    headers={'Content-Disposition': 'attachment; filename="' + fname + '"'})

@app.route('/api/admin/account/delete', methods=['POST'])
def admin_delete_account():
    u, err = need('admin')
    if err:
        return err
    name = str(body().get('name') or '').strip()
    with tx() as c:
        acct = c.execute('SELECT role FROM users WHERE name = ?', (name,)).fetchone()
        if not acct:
            return jsonify({'error': 'Account not found.'}), 404
        if acct['role'] == 'admin':
            return jsonify({'error': 'Admin accounts cannot be removed here.'}), 400
        if c.execute('SELECT 1 FROM users WHERE parent = ?', (name,)).fetchone():
            return jsonify({'error': 'Remove this reseller\'s sub-resellers first.'}), 400
        c.execute('DELETE FROM sessions WHERE name = ?', (name,))
        c.execute('DELETE FROM prices WHERE reseller = ?', (name,))
        c.execute('DELETE FROM users WHERE name = ?', (name,))
        c.commit()
    log_activity(u['name'], u['role'], 'account_delete', name)
    return jsonify({'ok': True})

@app.route('/api/admin/account/password', methods=['POST'])
def admin_set_account_password():
    u, err = need('admin')
    if err:
        return err
    d = body()
    name = str(d.get('name') or '').strip()
    pw = str(d.get('password') or '')
    if len(pw) < 6 or len(pw) > 64:
        return jsonify({'error': 'Password must be 6-64 characters.'}), 400
    with tx() as c:
        if not c.execute('SELECT 1 FROM users WHERE name = ?', (name,)).fetchone():
            return jsonify({'error': 'Account not found.'}), 404
        c.execute('UPDATE users SET pass = ?, plain = ? WHERE name = ?', (generate_password_hash(pw), pw, name))
        c.commit()
    log_activity(u['name'], u['role'], 'password_change', name)
    return jsonify({'ok': True})

def sub_price_rows(c, sub):
    items = [(1, '100'), (1, '200')] + [(r['days'], r['pack']) for r in admin_length_rows(c)]
    rows = []
    for days, pack in items:
        cost = likes_reseller_cost(c, days, pack)
        amt = sub_override(c, sub, days, pack)
        label = (pack + ' likes · one-time') if days == 1 else (pack + ' likes per day · ' + str(days) + ' days')
        rows.append({'days': days, 'pack': pack, 'label': label, 'cost': cost, 'amount': amt if amt > 0 else None})
    return rows

@app.route('/api/admin/sub-likes')
def admin_sub_likes_get():
    u, err = need('admin')
    if err:
        return err
    sub = str(request.args.get('sub') or '').strip()
    with tx() as c:
        row = c.execute('SELECT parent FROM users WHERE name = ?', (sub,)).fetchone()
        if not row or not row['parent']:
            return jsonify({'error': 'Choose a sub-reseller.'}), 400
        rows = sub_price_rows(c, sub)
    return jsonify({'rows': rows})

@app.route('/api/admin/sub-likes', methods=['POST'])
def admin_sub_likes_save():
    u, err = need('admin')
    if err:
        return err
    d = body()
    sub = str(d.get('sub') or '').strip()
    pack = str(d.get('pack') or '')
    days = likes_int(d.get('days'))
    if pack not in ('100', '200') or days is None or days < 1:
        return jsonify({'error': 'Choose a valid likes item.'}), 400
    try:
        amount = money(d.get('amount') or 0)
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter a valid price.'}), 400
    if amount < 0:
        return jsonify({'error': 'Prices cannot be negative.'}), 400
    with tx() as c:
        row = c.execute('SELECT parent FROM users WHERE name = ?', (sub,)).fetchone()
        if not row or not row['parent']:
            return jsonify({'error': 'Choose a sub-reseller.'}), 400
        c.execute('INSERT OR REPLACE INTO prices(reseller, product, duration, amount) VALUES(?,?,?,?)',
                  (sub, 'likes-' + pack, likes_dur_label(days), amount))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/admin/feed')
def admin_feed():
    u, err = need('admin')
    if err:
        return err
    items = []
    with tx() as c:
        for r in c.execute('SELECT * FROM likes_orders ORDER BY created DESC LIMIT 150').fetchall():
            o = likes_order_dict(r)
            if o['kind'] == 'subscribe':
                kind_label = 'Likes subscription'
                detail = str(o['pack']) + ' likes/day x ' + str(o['days']) + ' days'
            else:
                kind_label = 'Likes'
                detail = str(o['pack']) + ' likes'
                if o['likes_before'] is not None:
                    detail += ' · before ' + str(o['likes_before']) + ' → after ' + str(o['likes_after'])
            items.append({'type': kind_label, 'id': o['id'], 'time': o['created'], 'user': o['user'],
                          'role': o['seller_role'], 'target': 'UID ' + str(o['uid']) + (' · ' + o['nickname'] if o['nickname'] else ''),
                          'detail': detail, 'status': o['status'], 'amount': o['charged'] or 0})
        for r in c.execute('SELECT * FROM ffglory_orders ORDER BY created DESC LIMIT 150').fetchall():
            items.append({'type': 'Glory', 'id': r['id'], 'time': r['created'], 'user': r['user'], 'role': '',
                          'target': 'Clan ' + str(r['clan_id']) + ' · ' + str(r['region_name']),
                          'detail': 'Group ' + str(r['group_id']) + ' · ' + str(r['tier']), 'status': r['status'],
                          'amount': r['price'] or 0})
    items.sort(key=lambda x: str(x['time']), reverse=True)
    return jsonify({'items': items[:200]})

SUB_RESELLERS_ENABLED = True
COMPANY_NAME = ''

def _inv_unwrap(x):
    if not isinstance(x, dict):
        return {}
    inner = x.get('data')
    return inner if isinstance(inner, dict) else x

def _inv_pick(d, keys):
    for k in keys:
        if isinstance(d, dict) and d.get(k) not in (None, ''):
            return d[k]
    return None

@app.route('/api/ffglory/invoice/<group_id>')
def ffglory_invoice(group_id):
    u, err = need()
    if err:
        return err
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', group_id):
        return jsonify({'error': 'Invalid group id.'}), 400
    with tx() as c:
        order = c.execute('SELECT * FROM ffglory_orders WHERE group_id = ?', (group_id,)).fetchone()
        if not order or (u['role'] != 'admin' and order['user'] != u['name']):
            return jsonify({'error': 'Group not found.'}), 404
        me = c.execute('SELECT parent FROM users WHERE name = ?', (u['name'],)).fetchone()
    out = {}
    with ThreadPoolExecutor(max_workers=2) as ex:
        futs = {
            'glory': ex.submit(ffglory_request, 'POST', '/api/client/group-action', {'action': 'get-glory', 'group_id': group_id}),
            'clan': ex.submit(ffglory_request, 'POST', '/api/client/group-action', {'action': 'get-clan-info', 'group_id': group_id}),
        }
        for key, fut in futs.items():
            try:
                out[key] = fut.result(timeout=FFGLORY_HTTP_TIMEOUT + 2)
            except Exception:
                out[key] = {}
    glory = _inv_unwrap(out['glory'])
    clan = _inv_unwrap(out['clan'])
    bots = _inv_pick(glory, ['accounts', 'account_count', 'accounts_count', 'bots', 'bot_count'])
    if isinstance(bots, list):
        bots = len(bots)
    try:
        bots = int(bots)
    except (TypeError, ValueError):
        bots = 4  # one launch = 4 bots, as configured for this shop
    if me and me['parent']:
        seller_role = 'Sub-reseller'
    elif u['role'] == 'admin':
        seller_role = 'Admin'
    else:
        seller_role = 'Reseller'
    import hashlib
    invoice = {
        'company': COMPANY_NAME,
        'website': request.host_url.rstrip('/'),
        'invoice_no': 'SX-' + hashlib.sha256(group_id.encode()).hexdigest()[:8].upper(),
        'date': sl_stamp(),
        'seller': u['name'],
        'seller_role': seller_role,
        'guild_name': _inv_pick(clan, ['clan_name', 'guild_name', 'clanName', 'name']) or '',
        'guild_id': order['clan_id'],
        'guild_level': _inv_pick(clan, ['level', 'clan_level', 'guild_level']),
        'server': _inv_pick(clan, ['server', 'server_name']) or order['region_name'],
        'bots': bots,
        'launched_at': order['created'],
        'group_id': group_id,
        'status': order['status'],
    }
    return jsonify({'invoice': invoice})

@app.route('/api/ffglory/store/activity')
def ffglory_store_activity():
    u,err=need()
    if err:return err
    if product_blocked(u,'glory'):return jsonify({'error':'This product is not available for your account.'}),403
    with tx() as c:
        if u['role']=='admin':
            rows=c.execute('SELECT created,user,actor,role,group_id,action,detail FROM ffglory_activity ORDER BY id DESC LIMIT 300').fetchall()
        else:
            rows=c.execute('SELECT created,user,actor,role,group_id,action,detail FROM ffglory_activity WHERE user=? ORDER BY id DESC LIMIT 200',(u['name'],)).fetchall()
    return jsonify({'activity':[dict(r) for r in rows]})

@app.route('/api/ffglory/store/group-action',methods=['POST'])
def ffglory_store_group_action():
    u,err=need()
    if err:return err
    if product_blocked(u,'glory'):return jsonify({'error':'This product is not available for your account.'}),403
    d=body();gid=str(d.get('group_id') or '').strip();action=str(d.get('action') or '').strip()
    if action not in ('restart','stop','get-glory','get-clan-info') or not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',gid):return jsonify({'error':'Invalid action.'}),400
    with tx() as c:owned=c.execute('SELECT 1 FROM ffglory_orders WHERE group_id=? AND user=?',(gid,u['name'])).fetchone()
    if not owned:return jsonify({'error':'You can only manage your own Glory groups.'}),403
    try:
        result=ffglory_request('POST','/api/client/group-action',{'action':action,'group_id':gid})
        with tx() as c:
            if action in ('restart','stop','delete'):
                status={'restart':'running','stop':'stopped','delete':'deleted'}[action]
                c.execute('UPDATE ffglory_orders SET status=? WHERE group_id=? AND user=?',(status,gid,u['name']))
            log_ffglory_activity(c,u['name'],u['name'],u['role'],gid,action,'Reseller group action')
            c.commit()
        return jsonify(result)
    except (RuntimeError,ValueError) as exc:return jsonify({'error':str(exc)}),502

@app.route('/api/ffglory/overview')
def ffglory_overview():
    u, err = need('admin')
    if err:
        return err
    if not os.environ.get('FFGLORY_API_KEY', '').strip():
        return jsonify({'error': 'FFGlory API key is not set. Add FFGLORY_API_KEY in your hosting environment and restart the app.'}), 503

    # Run read-only requests concurrently so a slow endpoint does not multiply the wait time.
    calls = {
        'account': ('GET', '/api/auth/me'),
        'pricing': ('GET', '/api/pricing'),
        'groups': ('GET', '/api/client/my-groups'),
        'coupons': ('GET', '/api/client/my-coupons')
    }
    try:
        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = {name: executor.submit(ffglory_request, method, endpoint)
                       for name, (method, endpoint) in calls.items()}
            result = {name: future.result(timeout=FFGLORY_HTTP_TIMEOUT + 2)
                      for name, future in futures.items()}
        # Validate response shapes before the front-end consumes them.
        if not isinstance(result['account'], dict) or not isinstance(result['pricing'], dict):
            raise RuntimeError('FFGlory returned an unexpected account or pricing response.')
        if not isinstance(result['groups'], list) or not isinstance(result['coupons'], list):
            raise RuntimeError('FFGlory returned an unexpected groups or coupons response.')
        # Synchronize locally purchased reseller groups with the upstream List My Groups response.
        remote = {str(g.get('group_id')): g for g in result['groups'] if isinstance(g,dict) and g.get('group_id')}
        with tx() as c:
            for gid, g in remote.items():
                upstream_status = str(g.get('status') or 'unknown')[:40]
                c.execute('UPDATE ffglory_orders SET status=? WHERE group_id=?', (upstream_status,gid))
            remote_ids = set(remote)
            for local in c.execute('SELECT group_id,status FROM ffglory_orders').fetchall():
                if local['group_id'] not in remote_ids and local['status'] not in ('deleted','stopped'):
                    c.execute('UPDATE ffglory_orders SET status=? WHERE group_id=?', ('offline',local['group_id']))
            result['resellerOrders'] = [dict(r) for r in c.execute('SELECT * FROM ffglory_orders ORDER BY created DESC LIMIT 500')]
            result['activity'] = [dict(r) for r in c.execute('SELECT created,user,actor,role,group_id,action,detail FROM ffglory_activity ORDER BY id DESC LIMIT 500')]
            c.commit()
        return jsonify(result)
    except (RuntimeError, ValueError, TimeoutError) as exc:
        return jsonify({'error': str(exc)}), 502


@app.route('/api/ffglory/group-details', methods=['POST'])
def ffglory_group_details():
    u, err = need('admin')
    if err:
        return err
    group_id = str(body().get('group_id') or '').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', group_id):
        return jsonify({'error': 'Invalid group id.'}), 400
    out = {}
    with ThreadPoolExecutor(max_workers=2) as ex:
        futs = {
            'glory': ex.submit(ffglory_request, 'POST', '/api/client/group-action', {'action': 'get-glory', 'group_id': group_id}),
            'clan': ex.submit(ffglory_request, 'POST', '/api/client/group-action', {'action': 'get-clan-info', 'group_id': group_id}),
        }
        for key, fut in futs.items():
            try:
                out[key] = fut.result(timeout=FFGLORY_HTTP_TIMEOUT + 2)
            except Exception as exc:
                out[key] = {'error': str(exc)[:200]}
    return jsonify(out)

@app.route('/api/ffglory/groups', methods=['POST'])
def ffglory_launch_group():
    u, err = need('admin')
    if err:
        return err
    d = body()
    region = str(d.get('region') or '').strip()
    clan_id = str(d.get('clan_id') or '').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', region) or not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', clan_id):
        return jsonify({'error': 'Enter a valid region and clan ID.'}), 400
    try:
        return jsonify(ffglory_request('POST', '/api/client/auto-clan-group',
                                       {'region': region, 'clan_id': clan_id}))
    except (RuntimeError, ValueError) as exc:
        return jsonify({'error': str(exc)}), 502


@app.route('/api/ffglory/group-action', methods=['POST'])
def ffglory_group_action():
    u, err = need('admin')
    if err:
        return err
    d = body()
    action = str(d.get('action') or '').strip()
    group_id = str(d.get('group_id') or '').strip()
    if action not in ('restart', 'stop', 'delete', 'get-glory', 'get-clan-info') or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', group_id):
        return jsonify({'error': 'Invalid group action.'}), 400
    try:
        result = ffglory_request('POST', '/api/client/group-action', {'action': action, 'group_id': group_id})
        with tx() as c:
            if action in ('restart','stop','delete'):
                status = {'restart':'running','stop':'stopped','delete':'deleted'}[action]
                c.execute('UPDATE ffglory_orders SET status=? WHERE group_id=?', (status,group_id))
            owner_row = c.execute('SELECT user FROM ffglory_orders WHERE group_id=? LIMIT 1', (group_id,)).fetchone()
            owner = owner_row['user'] if owner_row else 'admin'
            log_ffglory_activity(c,owner,u['name'],u['role'],group_id,action,'Admin group action')
            c.commit()
        return jsonify(result)
    except (RuntimeError, ValueError) as exc:
        return jsonify({'error': str(exc)}), 502


@app.route('/api/ffglory/coupons', methods=['POST'])
def ffglory_create_coupon():
    u, err = need('admin')
    if err:
        return err
    d = body()
    try:
        basic = int(d.get('basic_credits', 0))
        premium = int(d.get('premium_credits', 0))
    except (TypeError, ValueError):
        return jsonify({'error': 'Credit amounts must be whole numbers.'}), 400
    if basic < 0 or basic > 100 or premium < 0 or premium > 20 or basic + premium < 1:
        return jsonify({'error': 'Basic credits must be 0–100 and premium credits 0–20; at least one is required.'}), 400
    try:
        return jsonify(ffglory_request('POST', '/api/client/create-coupon',
                                       {'basic_credits': basic, 'premium_credits': premium}))
    except (RuntimeError, ValueError) as exc:
        return jsonify({'error': str(exc)}), 502


@app.route('/api/ffglory/coupon-action', methods=['POST'])
def ffglory_cancel_coupon():
    u, err = need('admin')
    if err:
        return err
    code = str(body().get('code') or '').strip().upper()
    if not re.fullmatch(r'[A-Z0-9-]{3,40}', code):
        return jsonify({'error': 'Enter a valid coupon code.'}), 400
    try:
        return jsonify(ffglory_request('POST', '/api/client/cancel-coupon', {'code': code}))
    except (RuntimeError, ValueError) as exc:
        return jsonify({'error': str(exc)}), 502

@app.route('/')
def index():
    html = INDEX_HTML
    if html is None:
        with open(os.path.join(BASE, 'index.html'), encoding='utf-8') as f:
            html = f.read()
    return Response(html, mimetype='text/html')

@app.route('/api/login', methods=['POST'])
def login():
    d = body()
    name = (d.get('name') or '').strip()
    pw = d.get('pass') or ''
    with tx() as c:
        u = c.execute('SELECT * FROM users WHERE lower(name) = lower(?)', (name,)).fetchone()
        if not u or not check_password_hash(u['pass'], pw):
            log_activity(name[:60] or '?', '', 'failed_login', 'Wrong username or password')
            discord_send('online', '🔴 Failed login attempt',
                         [('👤 Username tried', name[:60] or '(empty)'), ('⚠️ Result', 'Wrong username or password')], 'red')
            return jsonify({'error': 'Incorrect username or password.'}), 401
        token = secrets.token_urlsafe(24)
        c.execute('INSERT INTO sessions VALUES(?,?,?)', (token, u['name'], int(time.time())))
        c.commit()
    LAST_SEEN[u['name']] = time.time()
    log_activity(u['name'], u['role'], 'login', 'Signed in')
    discord_send('online', '🟢 ' + u['name'] + ' is online',
                 [('👤 User', u['name']), ('🎭 Role', u['role'].title()), ('📍 Status', 'Just logged in and is using the site')], 'green')
    return jsonify({'token': token, 'name': u['name'], 'role': u['role'], 'expiresIn': SESSION_SECONDS})

USERNAME_RE = re.compile(r'[A-Za-z0-9_.-]{3,30}')
EMAIL_RE = re.compile(r'[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}')
RENAME_TARGETS = [('sessions', 'name'), ('prices', 'reseller'), ('assigned', 'owner'),
                  ('transactions', 'user'), ('transactions', 'by'), ('topup_requests', 'user'),
                  ('support_tickets', 'user'), ('support_messages', 'sender'), ('vps_orders', 'user'),
                  ('ffglory_orders', 'user'), ('notifications', 'user'), ('ffglory_activity', 'user'),
                  ('ffglory_activity', 'actor'), ('users', 'name')]

def rename_user(c, old, new):
    for table, col in RENAME_TARGETS:
        try:
            c.execute('UPDATE ' + table + ' SET ' + col + ' = ? WHERE ' + col + ' = ?', (new, old))
        except sqlite3.OperationalError:
            pass
    c.execute('UPDATE users SET parent = ? WHERE parent = ?', (new, old))

@app.route('/api/register', methods=['POST'])
def register():
    d = body()
    name = (d.get('name') or '').strip()
    email = (d.get('email') or '').strip().lower()
    pw = d.get('pass') or ''
    if not USERNAME_RE.fullmatch(name):
        return jsonify({'error': 'Username: 3-30 characters (letters, numbers, _ . -).'}), 400
    if not email or not EMAIL_RE.fullmatch(email) or len(email) > 120:
        return jsonify({'error': 'Enter a valid email address.'}), 400
    if len(pw) < 6 or len(pw) > 64:
        return jsonify({'error': 'Password must be 6-64 characters.'}), 400
    with tx() as c:
        if c.execute('SELECT 1 FROM users WHERE lower(name) = lower(?)', (name,)).fetchone():
            return jsonify({'error': 'That username is taken.'}), 400
        if c.execute('SELECT 1 FROM users WHERE lower(email) = ?', (email,)).fetchone():
            return jsonify({'error': 'That email is already registered.'}), 400
        c.execute('INSERT INTO users(name, pass, role, coins, plain, email) VALUES(?,?,?,?,?,?)',
                  (name, generate_password_hash(pw), 'customer', 0, pw, email))
        c.commit()
    log_activity(name, 'customer', 'register', 'Created a customer account')
    discord_send('online', '🆕 New customer registered', [('👤 User', name), ('📧 Email', email)], 'blue')
    return jsonify({'ok': True})

@app.route('/api/profile', methods=['POST'])
def update_profile():
    u, err = need()
    if err:
        return err
    d = body()
    with tx() as c:
        me = c.execute('SELECT * FROM users WHERE name = ?', (u['name'],)).fetchone()
        new_name = (d.get('newName') or '').strip() or me['name']
        if new_name != me['name']:
            if not USERNAME_RE.fullmatch(new_name):
                return jsonify({'error': 'Username: 3-30 characters (letters, numbers, _ . -).'}), 400
            if c.execute('SELECT 1 FROM users WHERE lower(name) = lower(?) AND name <> ?', (new_name, me['name'])).fetchone():
                return jsonify({'error': 'That username is taken.'}), 400
        email = (d.get('email') or '').strip().lower() or (me['email'] or '')
        if not email:
            return jsonify({'error': 'Email is required.'}), 400
        if 'webhook' in d:
            hook = str(d.get('webhook') or '').strip()
            if hook.lower() == 'off':
                hook = ''
            elif hook and not HOOK_RE.match(hook):
                return jsonify({'error': 'Enter a valid Discord webhook link, or type OFF to remove it.'}), 400
            c.execute('UPDATE users SET webhook = ? WHERE name = ?', (hook, u['name']))
        if email != (me['email'] or ''):
            if email and (not EMAIL_RE.fullmatch(email) or len(email) > 120):
                return jsonify({'error': 'Enter a valid email address.'}), 400
            if email and c.execute('SELECT 1 FROM users WHERE lower(email) = ? AND name <> ?', (email, me['name'])).fetchone():
                return jsonify({'error': 'That email is already used by another account.'}), 400
        new_pass = d.get('newPass') or ''
        if new_pass and (len(new_pass) < 6 or len(new_pass) > 64):
            return jsonify({'error': 'New password must be 6-64 characters.'}), 400
        avatar = me['avatar'] or ''
        if d.get('avatar') is not None:
            pic = str(d.get('avatar'))
            if pic == '':
                avatar = ''
            elif pic.startswith('data:image/') and len(pic) <= 300000:
                avatar = pic
            else:
                return jsonify({'error': 'Profile picture must be an image under 200 KB.'}), 400
        pw_hash = generate_password_hash(new_pass) if new_pass else me['pass']
        plain = me['plain'] or ''
        if new_pass:
            plain = new_pass
        if new_name != me['name']:
            rename_user(c, me['name'], new_name)
        c.execute('UPDATE users SET pass = ?, plain = ?, email = ?, avatar = ? WHERE name = ?',
                  (pw_hash, plain, email, avatar, new_name))
        c.commit()
    return jsonify({'ok': True, 'name': new_name})

@app.route('/api/admin/role', methods=['POST'])
def change_role():
    u, err = need('admin')
    if err:
        return err
    d = body()
    name = str(d.get('name') or '').strip()
    role = str(d.get('role') or '')
    if role not in ('customer', 'reseller'):
        return jsonify({'error': 'Choose customer or reseller.'}), 400
    with tx() as c:
        target = c.execute('SELECT role FROM users WHERE name = ?', (name,)).fetchone()
        if not target or target['role'] not in ('customer', 'reseller'):
            return jsonify({'error': 'Only customer and reseller accounts can change role.'}), 400
        c.execute('UPDATE users SET role = ? WHERE name = ?', (role, name))
        c.execute('DELETE FROM sessions WHERE name = ?', (name,))
        c.commit()
    log_activity(u['name'], u['role'], 'role', name + ' changed to ' + role)
    discord_send('online', '🎭 Role changed', [('👤 User', name), ('🎭 New role', role.title()), ('🛡️ By', u['name'])], 'amber')
    return jsonify({'ok': True})

SPEND_KINDS = ('purchase', 'vps', 'ffglory')

@app.route('/api/my/analytics')
def my_analytics():
    u, err = need()
    if err:
        return err
    now = now_sl()
    days = [(now - timedelta(days=i)).strftime('%Y-%m-%d') for i in range(6, -1, -1)]
    with tx() as c:
        me = c.execute('SELECT role, coins FROM users WHERE name = ?', (u['name'],)).fetchone()
        rows = [dict(r) for r in c.execute(
            'SELECT time, kind, amount, product, duration, qty, note, balance FROM transactions '
            'WHERE user = ? ORDER BY time DESC LIMIT 500', (u['name'],))]
        tops = [dict(r) for r in c.execute(
            'SELECT created AS time, amount, method, status, admin_note FROM topup_requests '
            'WHERE user = ? ORDER BY created DESC LIMIT 200', (u['name'],))]
    daily = {d: 0.0 for d in days}
    spent_total = topups_total = refunds_total = 0.0
    orders_week = 0
    activity = []
    for r in rows:
        k = r['kind']; amt = float(r['amount'] or 0); day = (r['time'] or '')[:10]
        if k in SPEND_KINDS and amt < 0:
            spent_total += -amt
            if day in daily:
                daily[day] += -amt
                orders_week += 1
            group, title = 'spend', (r['product'] or 'Purchase') + (' · ' + r['duration'] if r['duration'] else '')
        elif k == 'refund':
            refunds_total += amt; group, title = 'refund', 'Refund' + (' · ' + (r['product'] or '') if r['product'] else '')
        elif k == 'topup':
            topups_total += amt; group, title = 'topup', 'Balance added' + (' · ' + r['note'] if r['note'] else '')
        elif k == 'deduct':
            group, title = 'other', 'Balance removed' + (' · ' + r['note'] if r['note'] else '')
        else:
            group, title = 'other', (r['product'] or k.title())
        activity.append({'time': r['time'], 'title': title, 'amount': amt, 'group': group, 'status': 'done'})
    pending = 0
    for t in tops:
        amt = float(t['amount'] or 0)
        if t['status'] == 'pending':
            pending += 1
        activity.append({'time': t['time'], 'title': 'Top-up request' + (' · ' + t['method'] if t['method'] else ''),
                         'amount': amt, 'group': 'topup', 'status': t['status'] or 'pending'})
    activity.sort(key=lambda a: a['time'] or '', reverse=True)
    return jsonify({
        'role': me['role'], 'balance': float(me['coins'] or 0),
        'spent_week': round(sum(daily.values()), 2), 'orders_week': orders_week,
        'spent_total': round(spent_total, 2), 'topups_total': round(topups_total, 2),
        'refunds_total': round(refunds_total, 2), 'pending_topups': pending,
        'days': [{'date': d, 'spent': round(daily[d], 2)} for d in days],
        'activity': activity[:300],
    })

@app.route('/api/logout', methods=['POST'])
def logout():
    who = current_user()
    with tx() as c:
        c.execute('DELETE FROM sessions WHERE token = ?', (request.headers.get('X-Token', ''),))
        c.commit()
    if who:
        LAST_SEEN.pop(who['name'], None)
        log_activity(who['name'], who['role'], 'logout', 'Signed out')
        discord_send('online', '⚪ ' + who['name'] + ' went offline',
                     [('👤 User', who['name']), ('🎭 Role', who['role'].title()), ('📍 Status', 'Logged out')], 'grey')
    return jsonify({'ok': True})

@app.route('/api/ping', methods=['POST'])
def ping():
    u, err = need()
    if err:
        return err
    touch_presence(u['name'], u['role'])
    with tx() as c:
        m = is_maintenance(c)
    return jsonify({'ok': True, 'maintenance': m})

def init_vps():
    with tx() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS vps_plans(id TEXT PRIMARY KEY, name TEXT, base_gb INTEGER, price_rs REAL, extra_gb_rs REAL,
            cpu TEXT, ram TEXT, disk TEXT, bandwidth TEXT, pos INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS vps_orders(id TEXT PRIMARY KEY, user TEXT, plan_id TEXT, plan_name TEXT, vps_user TEXT,
            vps_pass TEXT, months INTEGER, gb INTEGER, total REAL, status TEXT, created TEXT, starts INTEGER DEFAULT 0,
            expires INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS notifications(id TEXT PRIMARY KEY, user TEXT, message TEXT, created TEXT, read INTEGER DEFAULT 0);
        """)

def _vps_alter():
    with tx() as c:
        for col in ('slots INTEGER DEFAULT 0', 'ram_mb INTEGER DEFAULT 0'):
            try:
                c.execute('ALTER TABLE vps_orders ADD COLUMN ' + col)
            except Exception:
                pass
        c.commit()

init_vps()
_vps_alter()

DEFAULT_VPS_CFG = {'slots': [1, 2, 3, 5, 10],
                   'ram': [{'id': 'r512', 'label': '512 MB', 'mb': 512, 'price': 200},
                           {'id': 'r1g', 'label': '1 GB', 'mb': 1024, 'price': 350}]}

def vps_config(c):
    row = c.execute("SELECT value FROM settings WHERE key = 'vps_config'").fetchone()
    cfg = None
    if row and row['value']:
        try:
            cfg = json.loads(row['value'])
        except Exception:
            cfg = None
    if cfg is None:
        cfg = json.loads(json.dumps(DEFAULT_VPS_CFG))
    for t in cfg.get('ram', []):
        t.setdefault('customer_price', t.get('price', 0))
    return cfg

@app.route('/api/vps/config', methods=['POST'])
def save_vps_config():
    u, err = need('admin')
    if err:
        return err
    d = body()
    try:
        slots = sorted({int(x) for x in (d.get('slots') or []) if 1 <= int(x) <= 50})
    except (TypeError, ValueError):
        return jsonify({'error': 'Slot counts must be whole numbers.'}), 400
    if not slots:
        return jsonify({'error': 'Add at least one slot option.'}), 400
    ram = []
    for t in (d.get('ram') or [])[:10]:
        if not isinstance(t, dict):
            return jsonify({'error': 'Check the RAM tiers.'}), 400
        try:
            mb = int(float(t.get('mb')))
            price = float(t.get('price'))
            cprice = float(t.get('customer_price', price))
        except (TypeError, ValueError):
            return jsonify({'error': 'Each RAM tier needs a size and price.'}), 400
        label = str(t.get('label') or '').strip()[:20]
        if not label or not 128 <= mb <= 65536 or price < 0 or cprice < 0:
            return jsonify({'error': 'Check each RAM tier size and price.'}), 400
        ram.append({'id': str(t.get('id') or '') or uuid.uuid4().hex[:8], 'label': label, 'mb': mb, 'price': price, 'customer_price': cprice})
    if not ram:
        return jsonify({'error': 'Add at least one RAM tier.'}), 400
    with tx() as c:
        c.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('vps_config', ?)",
                  (json.dumps({'slots': slots, 'ram': ram}),))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/vps/plans', methods=['POST'])
def save_vps_plan():
    u, err = need('admin')
    if err:
        return err
    d = body()
    name = str(d.get('name') or '').strip()[:60]
    try:
        base_gb = int(d.get('base_gb'))
        price = float(d.get('price_rs'))
        extra = float(d.get('extra_gb_rs') or 0)
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter valid numbers for GB and price.'}), 400
    if not name or base_gb < 1 or price < 0 or extra < 0:
        return jsonify({'error': 'Plan name, GB and price are required.'}), 400
    pid = str(d.get('id') or '').strip() or uuid.uuid4().hex
    with tx() as c:
        pos = c.execute('SELECT COALESCE(MAX(pos), 0) + 1 FROM vps_plans').fetchone()[0]
        c.execute('INSERT INTO vps_plans VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET '
                  'name=excluded.name, base_gb=excluded.base_gb, price_rs=excluded.price_rs, extra_gb_rs=excluded.extra_gb_rs, '
                  'cpu=excluded.cpu, ram=excluded.ram, disk=excluded.disk, bandwidth=excluded.bandwidth',
                  (pid, name, base_gb, price, extra, str(d.get('cpu') or '')[:40], str(d.get('ram') or '')[:40],
                   str(d.get('disk') or '')[:40], str(d.get('bandwidth') or '')[:40], pos))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/vps/plans/<path:pid>', methods=['DELETE'])
def delete_vps_plan(pid):
    u, err = need('admin')
    if err:
        return err
    with tx() as c:
        c.execute('DELETE FROM vps_plans WHERE id = ?', (pid,))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/vps/order', methods=['POST'])
def vps_order():
    u, err = need()
    if err:
        return err
    d = body()
    username = str(d.get('username') or '').strip()
    password = str(d.get('password') or '')
    if not re.fullmatch(r'[a-z0-9_-]{3,24}', username):
        return jsonify({'error': 'Username: 3-24 characters, lowercase letters, numbers, _ or -.'}), 400
    if len(password) < 6 or len(password) > 64:
        return jsonify({'error': 'Password must be 6-64 characters.'}), 400
    try:
        slots = int(d.get('slots'))
        months = int(d.get('months'))
    except (TypeError, ValueError):
        return jsonify({'error': 'Choose app slots and months.'}), 400
    if not 1 <= months <= 12:
        return jsonify({'error': 'Months must be 1 to 12.'}), 400
    with tx() as c:
        cfg = vps_config(c)
        if slots not in cfg['slots']:
            return jsonify({'error': 'Choose a valid number of app slots.'}), 400
        tier = next((t for t in cfg['ram'] if t['id'] == str(d.get('ram_id') or '')), None)
        if not tier:
            return jsonify({'error': 'Choose a RAM tier.'}), 400
        unit_price = float(tier.get('customer_price', tier['price'])) if u['role'] == 'customer' else float(tier['price'])
        total = money(slots * unit_price * months / USD_LKR_RATE)
        me = c.execute('SELECT coins FROM users WHERE name = ?', (u['name'],)).fetchone()
        if money(me['coins']) < total:
            return jsonify({'error': 'Insufficient balance. Required: ' + lkr(total), 'required': total}), 400
        oid = uuid.uuid4().hex
        plan_name = f"{slots} app slot(s) \u00b7 {tier['label']}"
        c.execute('UPDATE users SET coins = coins - ? WHERE name = ?', (total, u['name']))
        record_tx(c, u['name'], 'vps', -total, u['name'], plan_name, f'{months} month(s)', 1, username)
        c.execute('INSERT INTO vps_orders(id,user,plan_id,plan_name,vps_user,vps_pass,months,gb,total,status,created,starts,expires,slots,ram_mb) '
                  'VALUES(?,?,?,?,?,?,?,?,?,?,?,0,0,?,?)',
                  (oid, u['name'], tier['id'], plan_name, username, password, months, 0, total, 'pending', sl_stamp(), slots, tier['mb']))
        c.commit()
    return jsonify({'ok': True, 'id': oid, 'total': total})

@app.route('/api/vps/orders/<path:oid>/approve', methods=['POST'])
def vps_approve(oid):
    u, err = need('admin')
    if err:
        return err
    d = body()
    with tx() as c:
        o = c.execute('SELECT * FROM vps_orders WHERE id = ?', (oid,)).fetchone()
        if not o:
            return jsonify({'error': 'Order not found.'}), 404
        if o['status'] != 'pending':
            return jsonify({'error': 'This order is not pending.'}), 400
        try:
            months = max(1, min(60, int(d.get('months') or o['months'])))
        except (TypeError, ValueError):
            months = o['months']
        start = int(time.time())
        expires = start + months * 30 * 86400
        c.execute("UPDATE vps_orders SET status = 'active', starts = ?, expires = ?, months = ? WHERE id = ?",
                  (start, expires, months, oid))
        c.execute('INSERT INTO notifications VALUES(?,?,?,?,0)',
                  (uuid.uuid4().hex, o['user'], f"Your {o['plan_name']} VPS is active. Open the VPS page to log in to your VPS panel.", sl_stamp()))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/vps/orders/<path:oid>/reject', methods=['POST'])
def vps_reject(oid):
    u, err = need('admin')
    if err:
        return err
    with tx() as c:
        o = c.execute('SELECT * FROM vps_orders WHERE id = ?', (oid,)).fetchone()
        if not o:
            return jsonify({'error': 'Order not found.'}), 404
        if o['status'] != 'pending':
            return jsonify({'error': 'Only pending orders can be rejected.'}), 400
        c.execute("UPDATE vps_orders SET status = 'rejected' WHERE id = ?", (oid,))
        c.execute('UPDATE users SET coins = coins + ? WHERE name = ?', (o['total'], o['user']))
        record_tx(c, o['user'], 'refund', o['total'], 'admin', o['plan_name'], f"{o['months']} month(s)", 1, 'VPS order rejected')
        c.execute('INSERT INTO notifications VALUES(?,?,?,?,0)',
                  (uuid.uuid4().hex, o['user'], f"Your {o['plan_name']} VPS order was rejected and refunded to your balance.", sl_stamp()))
        c.commit()
    return jsonify({'ok': True})

THEME_VARS_PY = ['--bg', '--panel', '--line', '--txt', '--mut', '--acc', '--acc2', '--red', '--ok']

@app.route('/api/theme', methods=['GET'])
def get_theme():
    with tx() as c:
        row = c.execute("SELECT value FROM settings WHERE key = 'theme'").fetchone()
    try:
        colors = json.loads(row['value']) if row and row['value'] else {}
    except Exception:
        colors = {}
    return jsonify({'colors': {k: v for k, v in colors.items() if k in THEME_VARS_PY}})

@app.route('/api/theme', methods=['POST'])
def save_theme():
    u, err = need('admin')
    if err:
        return err
    colors = body().get('colors') or {}
    clean = {}
    for k, v in colors.items():
        if k not in THEME_VARS_PY or not re.fullmatch(r'#[0-9a-fA-F]{6}', str(v)):
            return jsonify({'error': 'Invalid colour value.'}), 400
        clean[k] = str(v).lower()
    with tx() as c:
        c.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('theme', ?)", (json.dumps(clean),))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/vps/settings', methods=['POST'])
def save_vps_settings():
    u, err = need('admin')
    if err:
        return err
    url = str(body().get('panel_url') or '').strip()
    if url and not re.match(r'^https?://', url):
        return jsonify({'error': 'Link must start with https://'}), 400
    with tx() as c:
        c.execute("INSERT OR REPLACE INTO settings(key, value) VALUES('vps_panel_url', ?)", (url,))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/notifications/read', methods=['POST'])
def read_notifications():
    u, err = need()
    if err:
        return err
    with tx() as c:
        c.execute('UPDATE notifications SET read = 1 WHERE user = ?', (u['name'],))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/state')
def state():
    u, err = need()
    if err:
        return err
    touch_presence(u['name'], u['role'])
    with tx() as c:
        me = c.execute('SELECT * FROM users WHERE name = ?', (u['name'],)).fetchone()
        products, details = catalog(c)
        out = {'name': me['name'], 'role': me['role'], 'sub': bool(me['parent']), 'has_webhook': bool(me['webhook']), 'hidden_products': [x for x in (me['hidden_products'] or '').split(',') if x], 'disabled_products': [k for k in ('glory', 'likes', 'keys') if product_off_c(c, k)], 'balance': money(me['coins']),
               'productPrices': [dict(r) for r in c.execute('SELECT product, duration, price FROM product_prices')],
               'products': products,
               'durations': [d['label'] for d in details], 'durationDetails': details, 'units': UNITS,
               'prices': price_map(c, me['name']),
               'myKeys': [dict(r) for r in c.execute(
                   'SELECT product, duration, key, owner, date FROM assigned WHERE owner = ? ORDER BY rowid DESC',
                   (me['name'],))],
               'myTransactions': [dict(r) for r in c.execute(
                   'SELECT * FROM transactions WHERE user = ? ORDER BY rowid DESC LIMIT 200', (me['name'],))]}
        subs = {}
        for r in c.execute('SELECT product, duration FROM product_prices'):
            subs.setdefault(r['product'], []).append(r['duration'])
        out['productSubs'] = subs
        out['maintenance'] = is_maintenance(c)
        out['perms'] = fin_perms(c)
        c.execute("UPDATE vps_orders SET status = 'expired' WHERE status = 'active' AND expires < ?", (int(time.time()),))
        c.commit()
        out['vpsPlans'] = [dict(r) for r in c.execute('SELECT * FROM vps_plans ORDER BY pos, name')]
        vq = 'SELECT id, user, plan_id, plan_name, vps_user, vps_pass, months, gb, total, status, created, starts, expires, slots, ram_mb FROM vps_orders '
        if me['role'] == 'admin':
            out['vpsOrders'] = [dict(r) for r in c.execute(vq + 'ORDER BY created DESC LIMIT 300')]
        else:
            out['vpsOrders'] = [dict(r) for r in c.execute(vq + 'WHERE user = ? ORDER BY created DESC', (me['name'],))]
        row = c.execute("SELECT value FROM settings WHERE key = 'vps_panel_url'").fetchone()
        out['vpsPanelUrl'] = row['value'] if row else ''
        vcfg = vps_config(c)
        if me['role'] == 'customer':
            for t in vcfg['ram']:
                t['price'] = t.get('customer_price', t['price'])
        out['vpsConfig'] = vcfg
        out['email'] = me['email'] or ''
        out['avatar'] = me['avatar'] or ''
        out['notifications'] = [dict(r) for r in c.execute(
            'SELECT id, message FROM notifications WHERE user = ? AND read = 0 ORDER BY created', (me['name'],))]
        cfg = {r['key']: r['value'] for r in c.execute("SELECT key,value FROM settings WHERE key IN ('payment_instructions','support_email')")}
        out['settings'] = {'paymentInstructions': cfg.get('payment_instructions',''), 'supportEmail': cfg.get('support_email','')}
        out['topups'] = [dict(r) for r in c.execute(
            'SELECT id,user,amount,method,reference,status,created,reviewed_by,reviewed_at,admin_note FROM topup_requests ' +
            ('' if me['role'] == 'admin' else 'WHERE user = ? ') + 'ORDER BY rowid DESC LIMIT 100',
            (() if me['role'] == 'admin' else (me['name'],)))]
        out['downloads'] = [dict(r) for r in c.execute(
            'SELECT id,title,product,url,file_name,created,COALESCE(tier,0) AS tier,CASE WHEN file_data IS NULL THEN 0 ELSE 1 END AS has_file FROM downloads ORDER BY rowid DESC')]
        out['unlock'] = unlock_state(c, me['name'])
        for d in out['downloads']:
            d['locked'] = bool(me['role'] != 'admin' and (out['unlock']['account_locked'] or d['tier'] > out['unlock']['level']))
            if d['locked']:
                d['url'] = ''
                d['has_file'] = 0
        tickets = c.execute('SELECT * FROM support_tickets ' + ('' if me['role'] == 'admin' else 'WHERE user = ? ') + 'ORDER BY updated DESC LIMIT 100',
                            (() if me['role'] == 'admin' else (me['name'],))).fetchall()
        out['supportTickets'] = []
        for ticket in tickets:
            item = dict(ticket)
            item['messages'] = [dict(m) for m in c.execute('SELECT sender,role,message,created FROM support_messages WHERE ticket_id=? ORDER BY rowid', (ticket['id'],))]
            out['supportTickets'].append(item)
        if me['role'] in ('admin', 'financial'):
            out['discord'] = {}
            for k, key in HOOK_KEYS.items():
                row = c.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
                out['discord'][k] = (row['value'] if row else '') or ''
            out['admins'] = [{'name': r['name'], 'role': r['role']} for r in c.execute("SELECT name, role FROM users WHERE role IN ('admin','financial') ORDER BY rowid")]
            out['roleUsers'] = [dict(r) for r in c.execute(
                "SELECT name, role FROM users WHERE role IN ('customer','reseller') ORDER BY lower(name)")]
            out['allKeys'] = [dict(r) for r in c.execute(
                'SELECT product, duration, key, owner, date FROM assigned ORDER BY rowid DESC')]
            out['transactions'] = [dict(r) for r in c.execute(
                'SELECT * FROM transactions ORDER BY rowid DESC LIMIT 1000')]
            out['inventory'] = [dict(r) for r in c.execute(
                'SELECT product, duration, COUNT(*) AS count FROM inventory GROUP BY product, duration')]
            out['inventoryTotal'] = c.execute('SELECT COUNT(*) n FROM inventory').fetchone()['n']
            out['assignedTotal'] = c.execute('SELECT COUNT(*) n FROM assigned').fetchone()['n']
            out['resellers'] = [{'name': r['name'], 'balance': money(r['coins']), 'password': r['plain'] or '',
                                 'prices': price_map(c, r['name'])}
                                for r in c.execute("SELECT name, coins, plain FROM users WHERE role='reseller' ORDER BY rowid")]
    if u['role'] != 'admin':
        for k in ('discord', 'admins', 'transactions'):
            out.pop(k, None)
    return jsonify(out)

@app.route('/api/stock', methods=['POST'])
def add_stock():
    u, err = need_perm('keys')
    if err:
        return err
    d = body()
    lines = [k.strip() for k in (d.get('keys') or []) if k and str(k).strip()]
    if not lines:
        return jsonify({'error': 'Paste at least one existing key.'}), 400
    added = 0
    with tx() as c:
        if not valid_pair(c, d.get('product'), d.get('duration')):
            return jsonify({'error': 'Choose a valid product and duration.'}), 400
        seen = {r['key'].lower() for r in c.execute('SELECT key FROM inventory')}
        seen |= {r['key'].lower() for r in c.execute('SELECT key FROM assigned')}
        for key in lines:
            if key.lower() in seen:
                continue
            seen.add(key.lower())
            c.execute('INSERT INTO inventory VALUES(?,?,?,?)', (uuid.uuid4().hex, d['product'], d['duration'], key))
            added += 1
        c.commit()
    if added:
        discord_send('orders', '📦 Stock added', [('📦 Product', d['product']), ('⏳ Subscription', d['duration']),
                                                 ('🔢 Keys added', added), ('🛡️ By', u['name'])], 'blue')
    return jsonify({'added': added})

@app.route('/api/assign', methods=['POST'])
def assign():
    u, err = need()
    if err:
        return err
    if product_blocked(u, 'keys'):
        return jsonify({'error': 'This product is not available for your account.'}), 403
    if u['role'] == 'customer':
        return jsonify({'error': 'Customer accounts cannot generate keys.'}), 403
    d = body()
    product, duration = d.get('product'), d.get('duration')
    try:
        qty = max(1, min(20, int(d.get('qty') or 1)))
    except (TypeError, ValueError):
        qty = 1
    with tx() as c:
        if u['role'] != 'admin' and is_maintenance(c):
            return jsonify({'error': 'The site is under maintenance. Please try again later.', 'maintenance': True}), 503
        if not valid_pair(c, product, duration):
            return jsonify({'error': 'Choose a valid product and duration.'}), 400
        me = c.execute('SELECT * FROM users WHERE name = ?', (u['name'],)).fetchone()
        price = price_for(c, me['name'], product, duration)
        if price is None:
            return jsonify({'error': 'No price is set for this product and subscription yet.'}), 400
        avail = c.execute('SELECT * FROM inventory WHERE product=? AND duration=? ORDER BY rowid',
                          (product, duration)).fetchall()
        if len(avail) < qty:
            return jsonify({'error': f'Not enough keys in stock. Available: {len(avail)}'}), 400
        parent = me['parent'] or ''
        cost = None
        if parent:
            if c.execute('SELECT 1 FROM prices WHERE reseller=? AND product=? AND duration=?',
                         (me['name'], product, duration)).fetchone() is None:
                return jsonify({'error': 'No price is set for you on this item.'}), 400
            cost = price_for(c, parent, product, duration)
            if cost is None:
                return jsonify({'error': 'Your reseller has no price for this item yet.'}), 400
        total = money(price * qty)
        if parent:
            admin_share = money(cost * qty)
        else:
            admin_share = total
        margin = money(total - admin_share)
        if money(me['coins']) < total:
            return jsonify({'error': 'Insufficient balance. Required: ' + lkr(total), 'required': total}), 400
        now = sl_stamp()
        out = []
        for row in avail[:qty]:
            c.execute('INSERT INTO assigned VALUES(?,?,?,?,?,?)',
                      (uuid.uuid4().hex, row['product'], row['duration'], row['key'], me['name'], now))
            c.execute('DELETE FROM inventory WHERE id = ?', (row['id'],))
            out.append(row['key'])
        c.execute('UPDATE users SET coins = coins - ? WHERE name = ?', (total, me['name']))
        record_tx(c, me['name'], 'purchase', -total, me['name'], product, duration, qty, '\n'.join(out),
                  admin_share=admin_share, margin=margin, counterparty=parent)
        if parent and margin > 0:
            c.execute('UPDATE users SET coins = coins + ? WHERE name = ?', (margin, parent))
            record_tx(c, parent, 'margin', margin, me['name'], product, duration, qty, '',
                      note='Margin from ' + me['name'], admin_share=0, margin=margin, counterparty=me['name'])
        c.commit()
        bal = money(c.execute('SELECT coins FROM users WHERE name = ?', (me['name'],)).fetchone()['coins'])
    try:
        personal_notify_c(c, u['name'], 'Key purchased', [('Product', product), ('Duration', duration), ('Quantity', qty), ('Price', lkr(price))], 0x22C55E)
    except Exception:
        pass
    discord_send('orders', '🛒 Key purchased', [
        ('👤 User', me['name']), ('🎭 Role', u['role'].title()), ('📦 Product', product), ('⏳ Subscription', duration),
        ('🔢 Quantity', qty), ('💵 Price', lkr(price) + (' each' if qty > 1 else '')),
        ('💰 Total paid', lkr(total)), ('👛 Balance left', lkr(bal))], 'purple')
    return jsonify({'keys': out, 'total': total, 'balance': bal, 'price': price})

@app.route('/api/resellers', methods=['POST'])
def create_reseller():
    u, err = need_perm('resellers')
    if err:
        return err
    d = body()
    name = (d.get('name') or '').strip()
    pw = d.get('pass') or ''
    coins = max(0.0, money(d.get('coins') or 0))
    if not name or not pw:
        return jsonify({'error': 'Enter username and password.'}), 400
    with tx() as c:
        if c.execute('SELECT 1 FROM users WHERE lower(name) = lower(?)', (name,)).fetchone():
            return jsonify({'error': 'Username already exists.'}), 400
        c.execute('INSERT INTO users(name, pass, role, coins, plain) VALUES(?,?,?,?,?)',
                  (name, generate_password_hash(pw), 'reseller', coins, pw))
        if coins > 0:
            record_tx(c, name, 'topup', coins, u['name'], note='Starting balance')
        c.commit()
    discord_send('orders', '🆕 Reseller login created', [('👤 Username', name), ('👛 Starting balance', lkr(coins)), ('🛡️ By', u['name'])], 'blue')
    return jsonify({'ok': True})

@app.route('/api/resellers/<path:name>', methods=['DELETE'])
def delete_reseller(name):
    u, err = need_perm('resellers')
    if err:
        return err
    with tx() as c:
        if not c.execute("SELECT 1 FROM users WHERE name = ? AND role = 'reseller'", (name,)).fetchone():
            return jsonify({'error': 'Reseller not found.'}), 404
        c.execute('DELETE FROM users WHERE name = ?', (name,))
        c.execute('DELETE FROM prices WHERE reseller = ?', (name,))
        c.execute('DELETE FROM assigned WHERE owner = ?', (name,))
        c.execute('DELETE FROM sessions WHERE name = ?', (name,))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/prices', methods=['POST'])
def set_price():
    u, err = need_perm('prices')
    if err:
        return err
    d = body()
    try:
        amount = money(d.get('amount'))
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter a valid price.'}), 400
    if amount < 0:
        return jsonify({'error': 'Enter a valid price.'}), 400
    with tx() as c:
        if not valid_pair(c, d.get('product'), d.get('duration')):
            return jsonify({'error': 'Choose a valid product and duration.'}), 400
        if not c.execute("SELECT 1 FROM users WHERE name = ? AND role = 'reseller'", (d.get('reseller'),)).fetchone():
            return jsonify({'error': 'Select a reseller.'}), 400
        c.execute('INSERT OR REPLACE INTO prices VALUES(?,?,?,?)', (d['reseller'], d['product'], d['duration'], amount))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/coins', methods=['POST'])
def change_coins():
    u, err = need_perm('balance')
    if err:
        return err
    d = body()
    try:
        amount = money(d.get('amount'))
    except (TypeError, ValueError):
        amount = 0.0
    if amount <= 0:
        return jsonify({'error': 'Select an account and enter a valid amount.'}), 400
    mode = d.get('mode')
    note = (d.get('note') or '').strip()[:120]
    with tx() as c:
        r = c.execute('SELECT * FROM users WHERE name = ?', (d.get('reseller'),)).fetchone()
        if not r:
            return jsonify({'error': 'Select an account and enter a valid amount.'}), 400
        if mode == 'remove' and money(r['coins']) < amount:
            return jsonify({'error': 'Insufficient balance.'}), 400
        delta = amount if mode == 'add' else -amount
        c.execute('UPDATE users SET coins = coins + ? WHERE name = ?', (delta, r['name']))
        record_tx(c, r['name'], 'topup' if mode == 'add' else 'deduct', delta, u['name'], note=note)
        c.commit()
        newbal = money(c.execute('SELECT coins FROM users WHERE name=?', (r['name'],)).fetchone()['coins'])
    discord_send('orders', ('💰 Balance added by admin' if mode == 'add' else '➖ Balance removed by admin'), [
        ('👤 Account', r['name']), ('💵 Amount', lkr(amount)), ('🛡️ By', u['name']),
        ('👛 New balance', lkr(newbal)), ('📝 Note', note or '-')], 'green' if mode == 'add' else 'red')
    return jsonify({'ok': True})

@app.route('/api/products', methods=['POST'])
def add_product():
    u, err = need_perm('products')
    if err:
        return err
    name = (body().get('name') or '').strip()[:60]
    if not name:
        return jsonify({'error': 'Type a product name.'}), 400
    with tx() as c:
        if c.execute('SELECT 1 FROM products WHERE lower(name) = lower(?)', (name,)).fetchone():
            return jsonify({'error': 'This product already exists.'}), 400
        pos = c.execute('SELECT COALESCE(MAX(pos), -1) + 1 AS p FROM products').fetchone()['p']
        c.execute('INSERT INTO products VALUES(?,?)', (name, pos))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/products/<path:old>', methods=['PUT', 'DELETE'])
def product_one(old):
    u, err = need_perm('products')
    if err:
        return err
    with tx() as c:
        if not c.execute('SELECT 1 FROM products WHERE name = ?', (old,)).fetchone():
            return jsonify({'error': 'Product not found.'}), 404
        if request.method == 'DELETE':
            c.execute('DELETE FROM inventory WHERE product = ?', (old,))
            c.execute('DELETE FROM prices WHERE product = ?', (old,))
            c.execute('DELETE FROM product_prices WHERE product = ?', (old,))
            c.execute('DELETE FROM products WHERE name = ?', (old,))
        else:
            new = (body().get('name') or '').strip()[:60]
            if not new:
                return jsonify({'error': 'Type a product name.'}), 400
            if new != old and c.execute('SELECT 1 FROM products WHERE lower(name) = lower(?)', (new,)).fetchone():
                return jsonify({'error': 'This product already exists.'}), 400
            c.execute('UPDATE products SET name = ? WHERE name = ?', (new, old))
            c.execute('UPDATE inventory SET product = ? WHERE product = ?', (new, old))
            c.execute('UPDATE assigned SET product = ? WHERE product = ?', (new, old))
            c.execute('UPDATE prices SET product = ? WHERE product = ?', (new, old))
            c.execute('UPDATE product_prices SET product = ? WHERE product = ?', (new, old))
            c.execute('UPDATE transactions SET product = ? WHERE product = ?', (new, old))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/durations', methods=['POST'])
def add_duration():
    u, err = need('admin')
    if err:
        return err
    d = body()
    try:
        label, amt = build_label(d.get('amount') or 1, d.get('unit'))
        price = max(0.0, money(d.get('price') or 0))
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter a valid time and price.'}), 400
    with tx() as c:
        if c.execute('SELECT 1 FROM durations WHERE label = ?', (label,)).fetchone():
            return jsonify({'error': 'This duration already exists.'}), 400
        pos = c.execute('SELECT COALESCE(MAX(pos), -1) + 1 AS p FROM durations').fetchone()['p']
        c.execute('INSERT INTO durations VALUES(?,?,?,?,?)', (label, amt, d['unit'], price, pos))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/durations/<path:old>', methods=['PUT', 'DELETE'])
def duration_one(old):
    u, err = need('admin')
    if err:
        return err
    with tx() as c:
        if not c.execute('SELECT 1 FROM durations WHERE label = ?', (old,)).fetchone():
            return jsonify({'error': 'Duration not found.'}), 404
        if request.method == 'DELETE':
            if c.execute('SELECT 1 FROM inventory WHERE duration = ?', (old,)).fetchone():
                return jsonify({'error': "Remove this duration's keys from stock first."}), 400
            c.execute('DELETE FROM prices WHERE duration = ?', (old,))
            c.execute('DELETE FROM product_prices WHERE duration = ?', (old,))
            c.execute('DELETE FROM durations WHERE label = ?', (old,))
        else:
            d = body()
            try:
                label, amt = build_label(d.get('amount') or 1, d.get('unit'))
                price = max(0.0, money(d.get('price') or 0))
            except (TypeError, ValueError):
                return jsonify({'error': 'Enter a valid time and price.'}), 400
            if label != old and c.execute('SELECT 1 FROM durations WHERE label = ?', (label,)).fetchone():
                return jsonify({'error': 'This duration already exists.'}), 400
            c.execute('UPDATE durations SET label=?, amount=?, unit=?, price=? WHERE label = ?',
                      (label, amt, d['unit'], price, old))
            if label != old:
                c.execute('UPDATE inventory SET duration = ? WHERE duration = ?', (label, old))
                c.execute('UPDATE assigned SET duration = ? WHERE duration = ?', (label, old))
                c.execute('UPDATE prices SET duration = ? WHERE duration = ?', (label, old))
                c.execute('UPDATE product_prices SET duration = ? WHERE duration = ?', (label, old))
                c.execute('UPDATE transactions SET duration = ? WHERE duration = ?', (label, old))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/account', methods=['POST'])
def change_account():
    u, err = need('admin')
    if err:
        return err
    d = body()
    with tx() as c:
        me = c.execute('SELECT * FROM users WHERE name = ?', (u['name'],)).fetchone()
        new_name = (d.get('newName') or '').strip() or me['name']
        if len(new_name) > 60:
            return jsonify({'error': 'Username is too long.'}), 400
        if new_name.lower() != me['name'].lower() and \
                c.execute('SELECT 1 FROM users WHERE lower(name) = lower(?)', (new_name,)).fetchone():
            return jsonify({'error': 'That username is taken.'}), 400
        new_pass = d.get('newPass') or ''
        if new_pass and len(new_pass) < 6:
            return jsonify({'error': 'New password must be at least 6 characters.'}), 400
        pw_hash = generate_password_hash(new_pass) if new_pass else me['pass']
        c.execute('UPDATE users SET name = ?, pass = ? WHERE name = ?', (new_name, pw_hash, me['name']))
        c.execute('UPDATE sessions SET name = ? WHERE name = ?', (new_name, me['name']))
        c.commit()
    return jsonify({'ok': True, 'name': new_name})


@app.route('/api/product-subs', methods=['POST'])
def product_sub_add():
    u, err = need_perm('subs')
    if err:
        return err
    d = body()
    if d.get('price') in (None, ''):
        return jsonify({'error': 'Enter a price.'}), 400
    try:
        label, amt = build_label(d.get('amount') or 1, d.get('unit'))
        price = money(d.get('price'))
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter a valid time and price.'}), 400
    if price < 0:
        return jsonify({'error': 'Enter a valid price.'}), 400
    with tx() as c:
        if not c.execute('SELECT 1 FROM products WHERE name = ?', (d.get('product'),)).fetchone():
            return jsonify({'error': 'Choose a product first.'}), 400
        if not c.execute('SELECT 1 FROM durations WHERE label = ?', (label,)).fetchone():
            pos = c.execute('SELECT COALESCE(MAX(pos), -1) + 1 AS p FROM durations').fetchone()['p']
            c.execute('INSERT INTO durations VALUES(?,?,?,?,?)', (label, amt, d['unit'], 0, pos))
        c.execute('INSERT OR REPLACE INTO product_prices VALUES(?,?,?)', (d['product'], label, price))
        c.commit()
    return jsonify({'ok': True, 'label': label})

@app.route('/api/product-prices', methods=['POST', 'DELETE'])
def product_price():
    u, err = need_perm('subs')
    if err:
        return err
    d = body()
    with tx() as c:
        if not valid_pair(c, d.get('product'), d.get('duration')):
            return jsonify({'error': 'Choose a valid product and subscription.'}), 400
        if request.method == 'DELETE':
            if c.execute('SELECT 1 FROM inventory WHERE product=? AND duration=?', (d['product'], d['duration'])).fetchone():
                return jsonify({'error': "Remove this subscription's keys from stock first."}), 400
            c.execute('DELETE FROM product_prices WHERE product=? AND duration=?', (d['product'], d['duration']))
            c.execute('DELETE FROM prices WHERE product=? AND duration=?', (d['product'], d['duration']))
            if not c.execute('SELECT 1 FROM product_prices WHERE duration=?', (d['duration'],)).fetchone() and \
               not c.execute('SELECT 1 FROM inventory WHERE duration=?', (d['duration'],)).fetchone():
                c.execute('DELETE FROM durations WHERE label=?', (d['duration'],))
        else:
            try:
                price = money(d.get('price'))
            except (TypeError, ValueError):
                return jsonify({'error': 'Enter a valid price.'}), 400
            if price < 0 or d.get('price') in (None, ''):
                return jsonify({'error': 'Enter a valid price.'}), 400
            c.execute('INSERT OR REPLACE INTO product_prices VALUES(?,?,?)', (d['product'], d['duration'], price))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/password', methods=['POST'])
def change_password():
    u, err = need()
    if err:
        return err
    d = body()
    new_pass = d.get('newPass') or ''
    if len(new_pass) < 6:
        return jsonify({'error': 'New password must be at least 6 characters.'}), 400
    with tx() as c:
        me = c.execute('SELECT * FROM users WHERE name = ?', (u['name'],)).fetchone()
        if not check_password_hash(me['pass'], d.get('currentPass') or ''):
            return jsonify({'error': 'Current password is wrong.'}), 400
        c.execute('UPDATE users SET pass = ?, plain = ? WHERE name = ?',
                  (generate_password_hash(new_pass), new_pass, me['name']))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/admin/financial-perms', methods=['POST'])
def save_financial_perms():
    u, err = need('admin')
    if err:
        return err
    d = body()
    perms = {k: bool(d.get(k)) for k in PERM_KEYS}
    with tx() as c:
        c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('financial_perms',?)", (json.dumps(perms),))
        c.commit()
    return jsonify({'ok': True, 'perms': perms})

@app.route('/api/admins', methods=['POST'])
def create_admin_user():
    u, err = need('admin')
    if err:
        return err
    d = body()
    name = (d.get('name') or '').strip()[:60]
    password = d.get('pass') or ''
    if not name or len(password) < 6:
        return jsonify({'error': 'Enter a username and a password of at least 6 characters.'}), 400
    with tx() as c:
        if c.execute('SELECT 1 FROM users WHERE lower(name)=lower(?)', (name,)).fetchone():
            return jsonify({'error': 'That username already exists.'}), 400
        c.execute('INSERT INTO users(name,pass,role,coins,plain) VALUES(?,?,?,?,?)',
                  (name, generate_password_hash(password), 'financial' if str(d.get('role') or '') == 'financial' else 'admin', 0, ''))
        c.commit()
    return jsonify({'ok': True, 'name': name})

@app.route('/api/admin/settings', methods=['POST'])
def save_portal_settings():
    u, err = need('admin')
    if err:
        return err
    d = body()
    instructions = (d.get('paymentInstructions') or '').strip()[:2000]
    email = (d.get('supportEmail') or '').strip()[:254]
    if email and ('@' not in email or ' ' in email):
        return jsonify({'error': 'Enter a valid support email address.'}), 400
    with tx() as c:
        c.execute('INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)', ('payment_instructions', instructions))
        c.execute('INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)', ('support_email', email))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/topups', methods=['POST'])
def submit_topup():
    u, err = need()
    if err:
        return err
    if u['role'] not in ('reseller', 'customer'):
        return jsonify({'error': 'Only reseller and customer accounts can request wallet top-ups.'}), 403
    try:
        amount = money(request.form.get('amount'))
    except (TypeError, ValueError):
        amount = 0
    method = (request.form.get('method') or '').strip()[:60]
    reference = (request.form.get('reference') or '').strip()[:120]
    proof = request.files.get('proof')
    if amount <= 0 or not method or not proof:
        return jsonify({'error': 'Enter an amount, payment method and screenshot.'}), 400
    if not proof.mimetype.startswith('image/'):
        return jsonify({'error': 'Payment proof must be an image.'}), 400
    data = proof.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        return jsonify({'error': 'Screenshot must be 5 MB or smaller.'}), 400
    with tx() as c:
        lim_row = c.execute('SELECT topup_limit FROM users WHERE name = ?', (u['name'],)).fetchone()
        limit = money(lim_row['topup_limit']) if lim_row and lim_row['topup_limit'] else 0
        if limit > 0:
            used = money(c.execute("SELECT COALESCE(SUM(amount),0) FROM topup_requests WHERE user = ? AND status IN ('pending','approved')",
                                   (u['name'],)).fetchone()[0])
            if money(used + amount) > limit:
                return jsonify({'error': 'This top-up goes over your limit of ' + lkr(limit) + '. Already used: ' + lkr(used) + '.'}), 400
        rid = uuid.uuid4().hex
        c.execute('INSERT INTO topup_requests(id,user,amount,method,reference,status,created,screenshot,screenshot_name,screenshot_type) VALUES(?,?,?,?,?,?,?,?,?,?)',
                  (rid, u['name'], amount, method, reference, 'pending', sl_stamp(),
                   sqlite3.Binary(data), os.path.basename(proof.filename or 'proof'), proof.mimetype))
        c.commit()
    discord_send('orders', '💳 New top-up request — waiting for admin', [
        ('👤 User', u['name']), ('💵 Amount to add', lkr(amount)), ('🏦 Method', method),
        ('🧾 Reference', reference or '-'), ('📌 Status', 'Pending approval')], 'amber')
    return jsonify({'ok': True, 'id': rid})

@app.route('/api/admin/topups/<rid>/proof')
def topup_proof(rid):
    u, err = need('admin')
    if err:
        return err
    with tx() as c:
        row = c.execute('SELECT screenshot,screenshot_name,screenshot_type FROM topup_requests WHERE id=?', (rid,)).fetchone()
    if not row or not row['screenshot']:
        return jsonify({'error': 'Payment proof not found.'}), 404
    return Response(row['screenshot'], mimetype=row['screenshot_type'] or 'application/octet-stream',
                    headers={'Content-Disposition': 'inline; filename="' + (row['screenshot_name'] or 'proof').replace('"','') + '"', 'X-Content-Type-Options': 'nosniff'})

@app.route('/api/admin/topups/<rid>/approve', methods=['POST'])
def approve_topup(rid):
    u, err = need('admin')
    if err:
        return err
    with tx() as c:
        row = c.execute('SELECT * FROM topup_requests WHERE id=?', (rid,)).fetchone()
        if not row:
            return jsonify({'error': 'Request not found.'}), 404
        if row['status'] != 'pending':
            return jsonify({'error': 'This request has already been reviewed.'}), 409
        user = c.execute('SELECT name FROM users WHERE name=? AND role=\'reseller\'', (row['user'],)).fetchone()
        if not user:
            return jsonify({'error': 'Reseller account no longer exists.'}), 404
        c.execute('UPDATE users SET coins=coins+? WHERE name=?', (row['amount'], row['user']))
        c.execute("UPDATE topup_requests SET status='approved',reviewed_by=?,reviewed_at=?,admin_note='Wallet credited' WHERE id=?",
                  (u['name'], sl_stamp(), rid))
        record_tx(c, row['user'], 'topup', row['amount'], u['name'], note='Approved wallet top-up · ' + row['method'])
        c.commit()
        newbal = money(c.execute('SELECT coins FROM users WHERE name=?', (row['user'],)).fetchone()['coins'])
    discord_send('orders', '✅ Top-up approved', [
        ('👤 User', row['user']), ('💵 Amount added', lkr(row['amount'])), ('🏦 Method', row['method']),
        ('🛡️ Approved by', u['name']), ('👛 New balance', lkr(newbal))], 'green')
    return jsonify({'ok': True})

@app.route('/api/admin/topups/<rid>/reject', methods=['POST'])
def reject_topup(rid):
    u, err = need('admin')
    if err:
        return err
    note = (body().get('note') or 'Payment could not be verified.').strip()[:300]
    with tx() as c:
        row = c.execute('SELECT status,user,amount,method FROM topup_requests WHERE id=?', (rid,)).fetchone()
        if not row:
            return jsonify({'error': 'Request not found.'}), 404
        if row['status'] != 'pending':
            return jsonify({'error': 'This request has already been reviewed.'}), 409
        c.execute("UPDATE topup_requests SET status='rejected',reviewed_by=?,reviewed_at=?,admin_note=? WHERE id=?",
                  (u['name'], sl_stamp(), note, rid))
        c.commit()
    discord_send('orders', '❌ Top-up rejected', [
        ('👤 User', row['user']), ('💵 Amount', lkr(row['amount'])), ('🏦 Method', row['method']),
        ('🛡️ Rejected by', u['name']), ('📝 Reason', note)], 'red')
    return jsonify({'ok': True})

@app.route('/api/support', methods=['POST'])
def create_support_ticket():
    u, err = need()
    if err:
        return err
    if u['role'] != 'reseller':
        return jsonify({'error': 'Only reseller accounts can open support tickets.'}), 403
    d = body()
    subject = (d.get('subject') or '').strip()[:100]
    message = (d.get('message') or '').strip()[:3000]
    category = (d.get('category') or 'Other').strip()[:60]
    if not subject or not message:
        return jsonify({'error': 'Enter a subject and message.'}), 400
    now = sl_stamp()
    with tx() as c:
        tid = uuid.uuid4().hex
        c.execute('INSERT INTO support_tickets VALUES(?,?,?,?,?,?,?)', (tid, u['name'], subject, category, 'open', now, now))
        c.execute('INSERT INTO support_messages VALUES(?,?,?,?,?,?)', (uuid.uuid4().hex, tid, u['name'], 'reseller', message, now))
        c.commit()
    discord_send('orders', '🎫 New support ticket', [('👤 User', u['name']), ('📂 Category', category),
                                                     ('📝 Subject', subject), ('💬 Message', message[:300])], 'blue')
    return jsonify({'ok': True, 'id': tid})

@app.route('/api/support/<tid>/reply', methods=['POST'])
def reply_support_ticket(tid):
    u, err = need()
    if err:
        return err
    message = (body().get('message') or '').strip()[:3000]
    if not message:
        return jsonify({'error': 'Type a message.'}), 400
    now = sl_stamp()
    with tx() as c:
        ticket = c.execute('SELECT * FROM support_tickets WHERE id=?', (tid,)).fetchone()
        if not ticket:
            return jsonify({'error': 'Support request not found.'}), 404
        if u['role'] != 'admin' and ticket['user'] != u['name']:
            return jsonify({'error': 'Not allowed.'}), 403
        role = 'admin' if u['role'] == 'admin' else 'reseller'
        status = 'answered' if role == 'admin' else 'open'
        c.execute('INSERT INTO support_messages VALUES(?,?,?,?,?,?)', (uuid.uuid4().hex, tid, u['name'], role, message, now))
        c.execute('UPDATE support_tickets SET status=?,updated=? WHERE id=?', (status, now, tid))
        c.commit()
    if role == 'reseller':
        discord_send('orders', '💬 Support reply from reseller', [('👤 User', u['name']), ('📝 Subject', ticket['subject']),
                                                                  ('💬 Message', message[:300])], 'blue')
    return jsonify({'ok': True})

@app.route('/api/admin/downloads', methods=['POST'])
def add_download():
    u, err = need('admin')
    if err:
        return err
    title = (request.form.get('title') or '').strip()[:120]
    product = (request.form.get('product') or '').strip()[:80]
    url = (request.form.get('url') or '').strip()[:1000]
    upload = request.files.get('file')
    if not product:
        return jsonify({'error': 'Enter the product name.'}), 400
    if not title:
        return jsonify({'error': 'Enter a download title.'}), 400
    if url and not url.lower().startswith(('https://','http://')):
        return jsonify({'error': 'Download links must start with http:// or https://.'}), 400
    data = None
    filename = None
    mimetype = None
    if upload:
        data = upload.read(8 * 1024 * 1024 + 1)
        if len(data) > 8 * 1024 * 1024:
            return jsonify({'error': 'File must be 8 MB or smaller.'}), 400
        filename = os.path.basename(upload.filename or 'download.bin')[:200]
        mimetype = upload.mimetype or 'application/octet-stream'
    if not url and not data:
        return jsonify({'error': 'Add an external link or upload a file.'}), 400
    with tx() as c:
        c.execute('INSERT INTO downloads(id,title,product,url,file_data,file_name,file_type,created) VALUES(?,?,?,?,?,?,?,?)',
                  (uuid.uuid4().hex, title, product, url, sqlite3.Binary(data) if data is not None else None,
                   filename, mimetype, sl_stamp()))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/downloads/<did>/file')
def download_file(did):
    u, err = need()
    if err:
        return err
    if u['role'] != 'admin':
        with tx() as c:
            lock = c.execute('SELECT download_locked FROM users WHERE name = ?', (u['name'],)).fetchone()
        if lock and lock['download_locked']:
            return jsonify({'error': 'Downloads are locked on your account. Contact the admin.'}), 403
    with tx() as c:
        row = c.execute('SELECT file_data,file_name,file_type,COALESCE(tier,0) AS tier FROM downloads WHERE id=?', (did,)).fetchone()
        if row and u['role'] != 'admin':
            lv = unlock_state(c, u['name'])
            if lv['account_locked'] or row['tier'] > lv['level']:
                return jsonify({'error': 'This download is locked. Top up to unlock it.'}), 403
    if not row or not row['file_data']:
        return jsonify({'error': 'File not found.'}), 404
    filename = (row['file_name'] or 'download').replace('"','')
    return Response(row['file_data'], mimetype=row['file_type'] or 'application/octet-stream',
                    headers={'Content-Disposition': 'attachment; filename="' + filename + '"', 'X-Content-Type-Options': 'nosniff'})

@app.route('/api/admin/downloads/<did>', methods=['DELETE'])
def delete_download(did):
    u, err = need('admin')
    if err:
        return err
    with tx() as c:
        c.execute('DELETE FROM downloads WHERE id=?', (did,))
        c.commit()
    return jsonify({'ok': True})

BACKUP_TABLES = ['users', 'products', 'durations', 'product_prices', 'prices', 'inventory', 'assigned', 'transactions', 'settings', 'topup_requests', 'support_tickets', 'support_messages', 'downloads', 'likes_orders', 'ffglory_orders', 'ffglory_activity']

@app.route('/api/admin/backup')
def make_backup():
    u, err = need('admin')
    if err:
        return err
    import gzip
    backup_obj = build_backup_data()
    backup_obj['purchase_summary'] = purchase_summary(backup_obj)
    raw = json.dumps(backup_obj, separators=(',', ':')).encode('utf-8')
    stamp = now_sl().strftime('%Y%m%d-%H%M')
    if request.args.get('gz') == '1':
        return Response(gzip.compress(raw, compresslevel=6), mimetype='application/gzip',
                        headers={'Content-Disposition': f'attachment; filename="ShadowX-backup-{stamp}.json.gz"'})
    return Response(raw, mimetype='application/json',
                    headers={'Content-Disposition': f'attachment; filename="ShadowX-backup-{stamp}.json"'})

@app.route('/api/admin/restore', methods=['POST'])
def restore_backup():
    u, err = need('admin')
    if err:
        return err
    import gzip
    raw = request.get_data(cache=True)
    if raw[:2] == b'\x1f\x8b':
        try:
            raw = gzip.decompress(raw)
        except Exception:
            return jsonify({'error': 'This file is not valid. Use the .json or .json.gz backup file.'}), 400
    try:
        data = json.loads(raw.decode('utf-8'))
    except Exception:
        return jsonify({'error': 'This file is not valid. Use the .json or .json.gz backup file.'}), 400
    if not isinstance(data, dict):
        return jsonify({'error': 'This file is not valid. Use the .json or .json.gz backup file.'}), 400
    if data.get('app') != 'ShadowXcheatZz dashboard':
        return jsonify({'error': 'This file is not a dashboard backup.'}), 400
    RESTORE_COLS = {
        'users': ['name', 'pass', 'role', 'coins', 'plain', 'parent', 'email', 'avatar'],
        'products': ['name', 'pos'], 'durations': ['label', 'amount', 'unit', 'price', 'pos'],
        'product_prices': ['product', 'duration', 'price'], 'prices': ['reseller', 'product', 'duration', 'amount'],
        'inventory': ['id', 'product', 'duration', 'key'], 'assigned': ['id', 'product', 'duration', 'key', 'owner', 'date'],
        'transactions': ['id', 'time', 'user', 'kind', 'amount', 'product', 'duration', 'qty', 'by', 'keys', 'balance', 'note',
                         'admin_share', 'margin', 'counterparty'],
        'settings': ['key', 'value'],
        'topup_requests': ['id', 'user', 'amount', 'method', 'reference', 'status', 'created', 'screenshot', 'screenshot_name',
                           'screenshot_type', 'reviewed_by', 'reviewed_at', 'admin_note'],
        'support_tickets': ['id', 'user', 'subject', 'category', 'status', 'created', 'updated'],
        'support_messages': ['id', 'ticket_id', 'sender', 'role', 'message', 'created'],
        'downloads': ['id', 'title', 'product', 'url', 'file_data', 'file_name', 'file_type', 'created'],
        'ffglory_orders': ['id', 'user', 'region_id', 'region_name', 'tier', 'clan_id', 'group_id', 'price', 'status', 'created'],
        'ffglory_activity': ['created', 'user', 'actor', 'role', 'group_id', 'action', 'detail'],
    }
    def bulk(c, verb, table, rows):
        # one executemany per table: far fewer round trips than row-by-row inserts
        if not rows:
            return
        schema = [r[1] for r in c.execute('PRAGMA table_info(' + table + ')').fetchall()]
        if not schema:
            return
        present = [k for k in rows[0].keys() if k in schema]
        if not present:
            return
        sql = verb + ' INTO ' + table + '(' + ', '.join(present) + ') VALUES(' + ', '.join('?' * len(present)) + ')'
        c.executemany(sql, [tuple(r.get(k) for k in present) for r in rows])

    counts = {}
    with tx() as c:
        # restore is a single write job: skip per-write disk syncs and keep temp data in memory
        c.execute('PRAGMA synchronous=OFF')
        c.execute('PRAGMA temp_store=MEMORY')
        c.execute('PRAGMA cache_size=-65536')

        user_rows = []
        for r in data.get('users', []):
            if r.get('role') not in ('admin', 'reseller', 'customer') or not r.get('name') or not r.get('pass'):
                continue
            if r.get('role') == 'admin' and r.get('name') == u['name']:
                c.execute('UPDATE users SET coins = ? WHERE name = ?', (money(r.get('coins')), u['name']))
                counts['admin wallet'] = 1
                continue
            user_rows.append({'name': r['name'], 'pass': r['pass'], 'role': r['role'], 'coins': money(r.get('coins')),
                              'plain': r.get('plain') or '', 'parent': r.get('parent') or '',
                              'email': r.get('email') or '', 'avatar': r.get('avatar') or ''})
        bulk(c, 'INSERT OR REPLACE', 'users', user_rows)
        bulk(c, 'INSERT OR IGNORE', 'likes_orders', data.get('likes_orders', []))
        counts['likes_orders'] = len(data.get('likes_orders', []))
        counts['accounts'] = len(user_rows)

        for t in ['products', 'durations', 'product_prices', 'prices']:
            rows = data.get(t, [])
            bulk(c, 'INSERT OR REPLACE', t, rows)
            counts[t] = len(rows)
        for t in ['inventory', 'assigned', 'transactions', 'ffglory_orders', 'ffglory_activity']:
            rows = data.get(t, [])
            bulk(c, 'INSERT OR IGNORE', t, rows)
            counts[t] = len(rows)
        for t in ['settings', 'topup_requests', 'support_tickets', 'support_messages', 'downloads']:
            rows = []
            for raw in data.get(t, []):
                item = dict(raw)
                for field in ('screenshot', 'file_data'):
                    if item.pop(field + '_base64', False) and item.get(field):
                        try:
                            item[field] = sqlite3.Binary(base64.b64decode(item[field], validate=True))
                        except Exception:
                            item[field] = None
                rows.append(item)
            bulk(c, 'INSERT OR REPLACE', t, rows)
            counts[t] = len(rows)
        c.commit()
    return jsonify({'ok': True, 'counts': counts})


@app.route('/api/admin/discord', methods=['POST'])
def save_discord():
    u, err = need('admin')
    if err:
        return err
    d = body()
    clean = {}
    for kind in HOOK_KEYS:
        if kind not in d:
            continue
        url = (d.get(kind) or '').strip()
        if url and not HOOK_RE.match(url):
            return jsonify({'error': HOOK_LABELS[kind] + ' link must be a Discord webhook URL (https://discord.com/api/webhooks/...).'}), 400
        clean[kind] = url
    with tx() as c:
        for kind, url in clean.items():
            c.execute('INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)', (HOOK_KEYS[kind], url))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/admin/discord/test', methods=['POST'])
def test_discord():
    u, err = need('admin')
    if err:
        return err
    kind = body().get('kind')
    if kind not in HOOK_KEYS:
        return jsonify({'error': 'Unknown webhook.'}), 400
    title = {'orders': '✅ Test — payments & orders hook works', 'online': '✅ Test — online activity hook works'}.get(kind, '✅ Test — backup hook works')
    ok, msg = discord_send(kind, title, [('🛡️ Sent by', u['name']), ('ℹ️ Info', 'Save the link first, then test.')], 'green', sync=True)
    return jsonify({'ok': ok, 'message': msg}), (200 if ok else 400)

@app.route('/api/admin/analytics')
def analytics():
    u, err = need('admin')
    if err:
        return err
    try:
        days = int(request.args.get('days', 30))
    except ValueError:
        days = 30
    days = days if days in (1, 7, 30, 90) else 30
    today = now_sl().date()
    start = today - timedelta(days=days - 1)
    start_s = start.strftime('%Y-%m-%d')
    out = {'days': days, 'start': start_s}
    with tx() as c:
        tx_rows = c.execute('SELECT time,user,kind,amount,product,duration,qty,by,note FROM transactions '
                            'WHERE substr(time,1,10) >= ? ORDER BY rowid', (start_s,)).fetchall()
        series = {}
        for i in range(days):
            dstr = (start + timedelta(days=i)).strftime('%Y-%m-%d')
            series[dstr] = {'date': dstr, 'revenue': 0.0, 'keys': 0, 'orders': 0, 'topups': 0.0}
        prod, res, hours = {}, {}, [0] * 24
        rev = keys = orders = approved = manual = removed = 0.0
        for t in tx_rows:
            day = (t['time'] or '')[:10]
            row = series.get(day)
            if t['kind'] == 'purchase':
                amt = -float(t['amount'] or 0)
                q = int(t['qty'] or 0)
                rev += amt; keys += q; orders += 1
                if row:
                    row['revenue'] += amt; row['keys'] += q; row['orders'] += 1
                p = prod.setdefault(t['product'] or '-', {'name': t['product'] or '-', 'revenue': 0.0, 'keys': 0})
                p['revenue'] += amt; p['keys'] += q
                r = res.setdefault(t['user'], {'name': t['user'], 'revenue': 0.0, 'keys': 0, 'orders': 0})
                r['revenue'] += amt; r['keys'] += q; r['orders'] += 1
                try:
                    hours[int((t['time'] or '')[11:13])] += 1
                except ValueError:
                    pass
            elif t['kind'] == 'topup':
                amt = float(t['amount'] or 0)
                if (t['note'] or '').startswith('Approved wallet top-up'):
                    approved += amt
                else:
                    manual += amt
                if row:
                    row['topups'] += amt
            elif t['kind'] == 'deduct':
                removed += -float(t['amount'] or 0)
        topups = c.execute('SELECT user,amount,method,status,created FROM topup_requests '
                           'WHERE substr(created,1,10) >= ?', (start_s,)).fetchall()
        methods = {}
        for r in topups:
            if r['status'] == 'approved':
                m = methods.setdefault(r['method'] or 'Other', {'name': r['method'] or 'Other', 'amount': 0.0, 'count': 0})
                m['amount'] += float(r['amount'] or 0); m['count'] += 1
        pend = c.execute("SELECT COUNT(*) n, COALESCE(SUM(amount),0) s FROM topup_requests WHERE status='pending'").fetchone()
        act = c.execute('SELECT time,user,role,event,detail FROM activity WHERE substr(time,1,10) >= ? ORDER BY id DESC LIMIT 400',
                        (start_s,)).fetchall()
        logins = [a for a in act if a['event'] == 'login']
        feed = []
        for a in act[:30]:
            feed.append({'time': a['time'], 'user': a['user'], 'kind': a['event'], 'text': a['detail'] or ''})
        for t in c.execute('SELECT time,user,kind,amount,product,duration,qty,note FROM transactions ORDER BY rowid DESC LIMIT 30'):
            text = ''
            if t['kind'] == 'purchase':
                text = '%s · %s × %s' % (t['product'], t['duration'], t['qty'])
            else:
                text = t['note'] or ''
            feed.append({'time': t['time'], 'user': t['user'], 'kind': t['kind'], 'amount': float(t['amount'] or 0), 'text': text})
        feed.sort(key=lambda x: x['time'] or '', reverse=True)
        stock = [dict(r) for r in c.execute('SELECT product, duration, COUNT(*) AS count FROM inventory GROUP BY product, duration ORDER BY count')]
        liability = c.execute("SELECT COALESCE(SUM(coins),0) s, COUNT(*) n FROM users WHERE role='reseller'").fetchone()
        stock_total = c.execute('SELECT COUNT(*) n FROM inventory').fetchone()['n']
        sold_total = c.execute('SELECT COUNT(*) n FROM assigned').fetchone()['n']
    now = time.time()
    online = sorted([n for n, ts in LAST_SEEN.items() if now - ts <= ONLINE_SECONDS])
    out.update({
        'totals': {'revenue': rev, 'keys': int(keys), 'orders': int(orders), 'topupApproved': approved, 'topupManual': manual,
                   'removed': removed, 'logins': len(logins), 'activeUsers': len({a['user'] for a in logins}),
                   'pendingCount': pend['n'], 'pendingAmount': float(pend['s']), 'walletTotal': float(liability['s']),
                   'resellers': liability['n'], 'stockLeft': stock_total, 'keysSoldAllTime': sold_total},
        'series': list(series.values()),
        'products': sorted(prod.values(), key=lambda x: -x['revenue'])[:6],
        'resellers': sorted(res.values(), key=lambda x: -x['revenue'])[:6],
        'methods': sorted(methods.values(), key=lambda x: -x['amount']),
        'hours': hours, 'online': online, 'lowStock': [x for x in stock if x['count'] <= 3][:8],
        'feed': feed[:25]})
    return jsonify(out)

# ===== Automatic backup to Discord =====
def purchase_summary(data):
    by = {}
    def entry(name):
        name = name or '-'
        return by.setdefault(name, {'name': name, 'likes_orders': 0, 'likes_charged': 0.0, 'glory_orders': 0, 'glory_charged': 0.0})
    for o in data.get('likes_orders', []):
        e = entry(o.get('user'))
        e['likes_orders'] += 1
        e['likes_charged'] = round(e['likes_charged'] + float(o.get('charged') or 0), 2)
    for o in data.get('ffglory_orders', []):
        e = entry(o.get('user'))
        e['glory_orders'] += 1
        e['glory_charged'] = round(e['glory_charged'] + float(o.get('price') or 0), 2)
    return sorted(by.values(), key=lambda x: x['name'].lower())

def build_backup_data():
    data = {'app': 'ShadowXcheatZz dashboard', 'version': 2,
            'created': datetime.now().isoformat(timespec='seconds')}
    with tx() as c:
        for t in BACKUP_TABLES:
            rows = []
            for row in c.execute(f'SELECT * FROM {t}'):
                item = dict(row)
                for field in ('screenshot', 'file_data'):
                    if isinstance(item.get(field), (bytes, bytearray)):
                        item[field] = base64.b64encode(item[field]).decode('ascii')
                        item[field + '_base64'] = True
                rows.append(item)
            data[t] = rows
    return data

def get_setting(key, default=''):
    try:
        with tx() as c:
            r = c.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
        return r['value'] if r and r['value'] is not None else default
    except Exception:
        return default

def set_setting(key, value):
    with tx() as c:
        c.execute('INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)', (key, str(value)))
        c.commit()

BACKUP_AFTER_PURCHASE = {'scheduled': False, 'lock': threading.Lock()}

def backup_after_purchase(delay=30):
    """Send a backup to Discord shortly after a purchase. Purchases in the same window share one backup."""
    with BACKUP_AFTER_PURCHASE['lock']:
        if BACKUP_AFTER_PURCHASE['scheduled']:
            return
        BACKUP_AFTER_PURCHASE['scheduled'] = True
    def run():
        with BACKUP_AFTER_PURCHASE['lock']:
            BACKUP_AFTER_PURCHASE['scheduled'] = False
        try:
            send_backup_to_discord()
        except Exception:
            pass
    t = threading.Timer(delay, run)
    t.daemon = True
    t.start()

def send_backup_to_discord():
    hook = get_hook('backup')
    if not hook:
        return False, 'No backup webhook saved yet.'
    import gzip
    packed = gzip.compress(json.dumps(build_backup_data()).encode('utf-8'))
    size = round(len(packed) / 1048576, 2)
    if len(packed) > 9.5 * 1024 * 1024:
        return False, f'Backup is {size} MB, which is over Discord\'s 10 MB limit.'
    name = 'ShadowX-backup-' + now_sl().strftime('%Y%m%d-%H%M') + '.json.gz'
    payload = {'username': 'dashboard storage',
               'content': '🗄️ Automatic backup · ' + sl_pretty() + ' · ' + str(size) + ' MB'}
    boundary = '----shadowx' + uuid.uuid4().hex
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="payload_json"\r\n'
            f'Content-Type: application/json\r\n\r\n{json.dumps(payload)}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="files[0]"; filename="{name}"\r\n'
            f'Content-Type: application/gzip\r\n\r\n').encode('utf-8')
    tail = f'\r\n--{boundary}--\r\n'.encode('utf-8')
    req = urllib.request.Request(hook, data=head + packed + tail,
                                 headers={'Content-Type': 'multipart/form-data; boundary=' + boundary,
                                          'User-Agent': 'DiscordBot (shadowx-dashboard, 1.0)'})
    try:
        urllib.request.urlopen(req, timeout=60).read()
        set_setting('discord_backup_last', str(int(time.time())))
        return True, 'Backup sent to Discord.'
    except Exception as e:
        return False, 'Discord refused the backup: ' + str(e)[:160]

def backup_scheduler():
    while True:
        try:
            hours = float(get_setting('discord_backup_hours', '2') or 2)
            last = float(get_setting('discord_backup_last', '0') or 0)
            if get_hook('backup') and time.time() - last >= hours * 3600:
                ok, msg = send_backup_to_discord()
                if not ok:
                    app.logger.warning('Discord backup failed: %s', msg)
        except Exception as e:
            app.logger.warning('Backup scheduler error: %s', e)
        time.sleep(60)

@app.route('/api/admin/backup-schedule', methods=['GET'])
def get_backup_schedule():
    u, err = need('admin')
    if err:
        return err
    return jsonify({'hours': float(get_setting('discord_backup_hours', '2') or 2)})

@app.route('/api/admin/backup-schedule', methods=['POST'])
def save_backup_schedule():
    u, err = need('admin')
    if err:
        return err
    try:
        hours = float(body().get('hours'))
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter a number of hours.'}), 400
    if not (0.5 <= hours <= 168):
        return jsonify({'error': 'Choose between 0.5 and 168 hours.'}), 400
    set_setting('discord_backup_hours', hours)
    return jsonify({'ok': True, 'hours': hours})

@app.route('/api/admin/backup-now', methods=['POST'])
def backup_now():
    u, err = need('admin')
    if err:
        return err
    ok, msg = send_backup_to_discord()
    return jsonify({'ok': ok, 'message': msg}), (200 if ok else 400)


# ---------- Sub-resellers, transfers, sub-reseller prices, admin accounts ----------
@app.route('/api/subresellers', methods=['POST'])
def create_subreseller():
    if not SUB_RESELLERS_ENABLED:
        return jsonify({'error': 'Sub-resellers are temporarily unavailable.'}), 503
    u, err = need('reseller')
    if err:
        return err
    d = body()
    name = (d.get('name') or '').strip()
    pw = d.get('pass') or ''
    if not USERNAME_RE.fullmatch(name):
        return jsonify({'error': 'Username: 3-30 characters (letters, numbers, _ . -).'}), 400
    if len(pw) < 6 or len(pw) > 64:
        return jsonify({'error': 'Password must be 6-64 characters.'}), 400
    with tx() as c:
        me = c.execute('SELECT * FROM users WHERE name = ?', (u['name'],)).fetchone()
        if me['parent']:
            return jsonify({'error': 'Sub-resellers cannot create sub-resellers.'}), 403
        lim = me['sub_limit'] if me['sub_limit'] is not None else -1
        if lim >= 0:
            cnt = c.execute('SELECT COUNT(*) FROM users WHERE parent = ?', (me['name'],)).fetchone()[0]
            if cnt >= lim:
                return jsonify({'error': 'You have reached your sub-reseller limit of ' + str(lim) + '.'}), 403
        if c.execute('SELECT 1 FROM users WHERE lower(name) = lower(?)', (name,)).fetchone():
            return jsonify({'error': 'That username is taken.'}), 400
        c.execute('INSERT INTO users(name, pass, role, coins, plain, parent) VALUES(?,?,?,?,?,?)',
                  (name, generate_password_hash(pw), 'reseller', 0, '', me['name']))
        c.commit()
    log_activity(u['name'], 'reseller', 'subreseller', 'Created sub-reseller ' + name)
    return jsonify({'ok': True})

@app.route('/api/transfer', methods=['POST'])
def transfer_to_sub():
    if not SUB_RESELLERS_ENABLED:
        return jsonify({'error': 'Sub-resellers are temporarily unavailable.'}), 503
    u, err = need('reseller')
    if err:
        return err
    d = body()
    to = (d.get('to') or '').strip()
    note = (d.get('note') or '').strip()[:120]
    try:
        amount = money(d.get('amount'))
    except (TypeError, ValueError):
        amount = 0.0
    if amount <= 0:
        return jsonify({'error': 'Enter a valid amount.'}), 400
    with tx() as c:
        me = c.execute('SELECT * FROM users WHERE name = ?', (u['name'],)).fetchone()
        if me['parent']:
            return jsonify({'error': "Sub-resellers don't have sub-reseller access."}), 403
        sub = c.execute('SELECT * FROM users WHERE name = ?', (to,)).fetchone()
        if not sub or sub['parent'] != me['name'] or sub['role'] != 'reseller':
            return jsonify({'error': 'You can only send money to your own sub-resellers.'}), 403
        if money(me['coins']) < amount:
            return jsonify({'error': 'Insufficient balance.'}), 400
        c.execute('UPDATE users SET coins = coins - ? WHERE name = ?', (amount, me['name']))
        c.execute('UPDATE users SET coins = coins + ? WHERE name = ?', (amount, sub['name']))
        record_tx(c, me['name'], 'transfer_out', -amount, me['name'], note=note, counterparty=sub['name'])
        record_tx(c, sub['name'], 'transfer_in', amount, me['name'], note=note, counterparty=me['name'])
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/sub-prices', methods=['POST'])
def set_sub_price():
    if not SUB_RESELLERS_ENABLED:
        return jsonify({'error': 'Sub-resellers are temporarily unavailable.'}), 503
    u, err = need('reseller')
    if err:
        return err
    d = body()
    sub_name = (d.get('sub') or '').strip()
    product, duration = d.get('product'), d.get('duration')
    try:
        amount = money(d.get('amount'))
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter a valid price.'}), 400
    with tx() as c:
        me = c.execute('SELECT * FROM users WHERE name = ?', (u['name'],)).fetchone()
        if me['parent']:
            return jsonify({'error': "Sub-resellers don't have sub-reseller access."}), 403
        if not valid_pair(c, product, duration):
            return jsonify({'error': 'Choose a valid product and duration.'}), 400
        sub = c.execute('SELECT * FROM users WHERE name = ?', (sub_name,)).fetchone()
        if not sub or sub['parent'] != me['name']:
            return jsonify({'error': 'Select one of your sub-resellers.'}), 403
        cost = price_for(c, me['name'], product, duration)
        if cost is None:
            return jsonify({'error': 'No cost price is set for you on this item yet.'}), 400
        if amount < cost:
            return jsonify({'error': 'Price cannot be lower than your cost (' + lkr(cost) + ').'}), 400
        c.execute('INSERT OR REPLACE INTO prices VALUES(?,?,?,?)', (sub['name'], product, duration, amount))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/sub-prices', methods=['DELETE'])
def remove_sub_price():
    if not SUB_RESELLERS_ENABLED:
        return jsonify({'error': 'Sub-resellers are temporarily unavailable.'}), 503
    u, err = need('reseller')
    if err:
        return err
    d = body()
    sub_name = (d.get('sub') or '').strip()
    product, duration = d.get('product'), d.get('duration')
    with tx() as c:
        me = c.execute('SELECT * FROM users WHERE name = ?', (u['name'],)).fetchone()
        if me['parent']:
            return jsonify({'error': "Sub-resellers don't have sub-reseller access."}), 403
        sub = c.execute('SELECT * FROM users WHERE name = ?', (sub_name,)).fetchone()
        if not sub or sub['parent'] != me['name']:
            return jsonify({'error': 'Select one of your sub-resellers.'}), 403
        c.execute('DELETE FROM prices WHERE reseller = ? AND product = ? AND duration = ?',
                  (sub['name'], product, duration))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/my/subs')
def my_subs():
    if not SUB_RESELLERS_ENABLED:
        return jsonify({'error': 'Sub-resellers are temporarily unavailable.'}), 503
    u, err = need('reseller')
    if err:
        return err
    with tx() as c:
        me = c.execute('SELECT * FROM users WHERE name = ?', (u['name'],)).fetchone()
        if me['parent']:
            return jsonify({'subs': [], 'items': [], 'sub_prices': []})
        subs = [dict(r) for r in c.execute('SELECT name, coins FROM users WHERE parent = ? ORDER BY name', (me['name'],))]
        sub_prices = [dict(r) for r in c.execute(
            'SELECT p.reseller AS sub, p.product, p.duration, p.amount FROM prices p '
            'JOIN users u ON u.name = p.reseller WHERE u.parent = ? ORDER BY p.reseller, p.product, p.duration',
            (me['name'],))]
        products, details = catalog(c)
        items = []
        for p in products:
            for d in details:
                cost = price_for(c, me['name'], p, d['label'])
                if cost is not None:
                    items.append({'product': p, 'duration': d['label'], 'cost': cost})
    return jsonify({'subs': subs, 'items': items, 'sub_prices': sub_prices,
                    'limit': me['sub_limit'] if me['sub_limit'] is not None else -1, 'count': len(subs)})

@app.route('/api/admin/account', methods=['POST'])
def admin_edit_account():
    u, err = need('admin')
    if err:
        return err
    d = body()
    name = str(d.get('name') or '').strip()
    new_name = str(d.get('newName') or '').strip() or name
    email = str(d.get('email') or '').strip().lower()
    with tx() as c:
        me = c.execute('SELECT * FROM users WHERE name = ?', (name,)).fetchone()
        if not me:
            return jsonify({'error': 'Account not found.'}), 404
        if new_name != me['name']:
            if not USERNAME_RE.fullmatch(new_name):
                return jsonify({'error': 'Username: 3-30 characters (letters, numbers, _ . -).'}), 400
            if c.execute('SELECT 1 FROM users WHERE lower(name) = lower(?) AND name <> ?', (new_name, me['name'])).fetchone():
                return jsonify({'error': 'That username is taken.'}), 400
        if email:
            if not EMAIL_RE.fullmatch(email) or len(email) > 120:
                return jsonify({'error': 'Enter a valid email address.'}), 400
            if c.execute('SELECT 1 FROM users WHERE lower(email) = ? AND name <> ?', (email, me['name'])).fetchone():
                return jsonify({'error': 'That email is already used by another account.'}), 400
        if new_name != me['name']:
            rename_user(c, me['name'], new_name)
        c.execute('UPDATE users SET email = ? WHERE name = ?', (email, new_name))
        if 'subLimit' in d:
            try:
                lim = int(d.get('subLimit'))
            except (TypeError, ValueError):
                return jsonify({'error': 'Sub-reseller limit must be a number (-1 for unlimited).'}), 400
            c.execute('UPDATE users SET sub_limit = ? WHERE name = ?', (max(lim, -1), new_name))
        if 'hiddenProducts' in d:
            keys = [k for k in (d.get('hiddenProducts') or []) if k in ('glory', 'likes', 'keys')]
            c.execute('UPDATE users SET hidden_products = ? WHERE name = ?', (','.join(keys), new_name))
        if 'downloadLocked' in d:
            c.execute('UPDATE users SET download_locked = ? WHERE name = ?',
                      (1 if d.get('downloadLocked') else 0, new_name))
        if 'topupLimit' in d:
            try:
                tl = money(d.get('topupLimit'))
            except (TypeError, ValueError):
                return jsonify({'error': 'Top-up limit must be a number (0 for no limit).'}), 400
            c.execute('UPDATE users SET topup_limit = ? WHERE name = ?', (max(tl, 0), new_name))
        c.commit()
    log_activity(u['name'], u['role'], 'account_edit', name + ' -> ' + new_name)
    return jsonify({'ok': True, 'name': new_name})

@app.route('/api/admin/downloads/<did>/tier', methods=['POST'])
def set_download_tier(did):
    u, err = need('admin')
    if err:
        return err
    try:
        tier = max(0, int(body().get('tier') or 0))
    except (TypeError, ValueError):
        return jsonify({'error': 'Tier must be a whole number (0 = always open).'}), 400
    with tx() as c:
        c.execute('UPDATE downloads SET tier = ? WHERE id = ?', (tier, did))
        c.commit()
    return jsonify({'ok': True})

@app.route('/api/admin/topup-step', methods=['POST'])
def set_topup_step():
    u, err = need('admin')
    if err:
        return err
    try:
        step = money(body().get('step'))
    except (TypeError, ValueError):
        return jsonify({'error': 'Enter a valid amount.'}), 400
    if step <= 0:
        return jsonify({'error': 'The top-up amount per unlock must be more than zero.'}), 400
    set_setting('topup_unlock_step', step)
    return jsonify({'ok': True})

@app.route('/api/admin/accounts')
def admin_accounts():
    u, err = need('admin')
    if err:
        return err
    name = (request.args.get('name') or '').strip()
    with tx() as c:
        if name:
            acct = c.execute('SELECT name, role, parent, coins, email, sub_limit, download_locked, topup_limit, hidden_products, plain, webhook FROM users WHERE name = ?', (name,)).fetchone()
            if not acct:
                return jsonify({'error': 'Account not found.'}), 404
            acct = dict(acct)
            if acct['parent'] and acct['role'] == 'reseller':
                acct['role'] = 'subreseller'
            txs = [dict(r) for r in c.execute(
                'SELECT id, time, kind, amount, product, duration, qty, counterparty, admin_share, margin, balance, note '
                'FROM transactions WHERE user = ? ORDER BY time DESC LIMIT 300', (name,))]
            subs = [r['name'] for r in c.execute('SELECT name FROM users WHERE parent = ? ORDER BY name', (name,))]
            used = c.execute("SELECT COALESCE(SUM(amount),0) FROM topup_requests WHERE user = ? AND status IN ('pending','approved')",
                             (name,)).fetchone()[0]
            return jsonify({'account': dict(acct), 'topup_used': money(used), 'transactions': txs, 'subs': subs,
                            'prices': price_map(c, name)})
        rows = [dict(r) for r in c.execute('SELECT name, role, parent, coins, email, sub_limit, download_locked, topup_limit, hidden_products FROM users ORDER BY role, name')]
        for r in rows:
            if r['parent'] and r['role'] == 'reseller':
                r['role'] = 'subreseller'
        for r in rows:
            r['subs'] = sum(1 for x in rows if x['parent'] == r['name'])
    return jsonify({'accounts': rows})

threading.Thread(target=backup_scheduler, daemon=True).start()
threading.Thread(target=subscriptions_loop, daemon=True).start()

def notify_dashboard_started():
    import time as _t
    _t.sleep(8)
    try:
        discord_send('backup', '🔄 Dashboard started', [('Time', sl_pretty()), ('Note', 'The server started. This also happens after an automatic redeploy.')], 'amber')
    except Exception:
        pass

threading.Thread(target=notify_dashboard_started, daemon=True).start()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', '5000')), debug=os.environ.get('FLASK_DEBUG') == '1')
