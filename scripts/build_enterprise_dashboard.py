# -*- coding: utf-8 -*-
"""Script to build the Enterprise Command Center Dashboard template (FEC 2.1)."""

import os

HTML_CONTENT = """<!DOCTYPE html>
<html lang="vi" class="dark">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>FLOOD ECONOMIC COMMANDER (FEC 2.1) — Bảng Chỉ Huy Điều Hành Kinh Tế Ngập Lụt Đô Thị</title>
  <!-- Tailwind CSS CDN -->
  <script src="https://cdn.tailwindcss.com"></script>
  <!-- Leaflet CSS & JS CDN -->
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <!-- Chart.js CDN -->
  <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
  <!-- Lucide Icons CDN -->
  <script src="https://unpkg.com/lucide@latest"></script>
  <style>
    body { background-color: #060b19; }
    .tactical-map { height: 440px; width: 100%; background: #0b1120; border-radius: 10px; }
    .pulse-marker {
      box-shadow: 0 0 0 rgba(239, 68, 68, 0.5);
      animation: pulse 2s infinite;
    }
    @keyframes pulse {
      0% { box-shadow: 0 0 0 0 rgba(239, 68, 68, 0.7); }
      70% { box-shadow: 0 0 0 14px rgba(239, 68, 68, 0); }
      100% { box-shadow: 0 0 0 0 rgba(239, 68, 68, 0); }
    }
    .leaflet-popup-content-wrapper {
      background: #0f172a;
      color: #f1f5f9;
      border: 1px solid #1e293b;
      border-radius: 8px;
    }
    .leaflet-popup-tip { background: #0f172a; }
    /* Scrollbar styling */
    ::-webkit-scrollbar { width: 5px; height: 5px; }
    ::-webkit-scrollbar-track { background: #070d1e; }
    ::-webkit-scrollbar-thumb { background: #1e293b; border-radius: 3px; }
    ::-webkit-scrollbar-thumb:hover { background: #334155; }
    .sidebar-link:hover { background: rgba(30, 41, 59, 0.6); }
    .sidebar-active { background: rgba(37, 99, 235, 0.2); border-left: 3px solid #3b82f6; color: #93c5fd; }
  </style>
</head>
<body class="bg-[#060b19] text-slate-100 min-h-screen flex flex-row font-sans overflow-x-hidden">

  <!-- ========================================================================= -->
  <!-- 1. ENTERPRISE SIDEBAR NAVIGATION (LEFT COLUMN - 256px)                     -->
  <!-- ========================================================================= -->
  <aside class="w-64 bg-[#081024] border-r border-slate-800/90 flex flex-col shrink-0 min-h-screen sticky top-0 h-screen z-40 hidden md:flex">
    <!-- Brand Logo Crest (From Image 2 Reference) -->
    <div class="p-4 border-b border-blue-900/40 flex items-center gap-3 bg-gradient-to-r from-[#040e29] to-[#08153c]">
      <div class="w-10 h-10 rounded-xl bg-gradient-to-br from-blue-600 via-indigo-600 to-cyan-400 flex items-center justify-center text-white shadow-lg shadow-blue-500/30 border border-cyan-400/50">
        <svg class="w-6 h-6 text-white" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M3 21h18"/>
          <path d="M5 21V7l4-2v16"/>
          <path d="M9 11l4-3v13"/>
          <path d="M13 14l4-2v9"/>
          <path d="M2 17c1.5-1 3.5-1 5 0s3.5 1 5 0 3.5-1 5 0 3.5 1 5 0"/>
        </svg>
      </div>
      <div class="flex items-baseline gap-1.5">
        <span class="text-2xl font-black text-transparent bg-clip-text bg-gradient-to-r from-cyan-400 via-blue-300 to-white tracking-widest font-sans drop-shadow-[0_0_12px_rgba(56,189,248,0.5)]">FEC</span>
        <span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-blue-950 text-cyan-400 border border-cyan-500/40 font-mono">2.1</span>
      </div>
    </div>

    <!-- Navigation Menu Items (Styled matching Image 2) -->
    <nav class="flex-1 px-3 py-3 space-y-1.5 text-xs overflow-y-auto">
      <!-- Item 1: Tổng quan / Bảng Chỉ Huy (Active - Gradient Blue Pill with Glow) -->
      <a href="/dashboard" class="flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-white font-bold transition shadow-lg shadow-blue-600/35 border border-blue-400/40" style="background: linear-gradient(90deg, #1d4ed8 0%, #2563eb 100%);">
        <i data-lucide="home" class="w-4 h-4 text-white"></i>
        <span>Tổng quan (Bảng Chỉ Huy)</span>
      </a>

      <!-- Item 2: Data Center (F01) -->
      <a href="/datacenter" class="sidebar-link flex items-center justify-between px-3 py-2.5 rounded-lg text-slate-300 font-medium transition group">
        <div class="flex items-center gap-3">
          <i data-lucide="database" class="w-4 h-4 text-cyan-400"></i>
          <span>Data Center (F01)</span>
        </div>
        <span class="text-[9px] font-black uppercase px-1.5 py-0.5 rounded bg-blue-600 text-white shadow-sm">NEW</span>
      </a>

      <!-- Item 3: Bản Đồ Ngập (F02) -->
      <a href="/flood-map" class="sidebar-link flex items-center justify-between px-3 py-2.5 rounded-lg text-slate-300 font-medium transition group">
        <div class="flex items-center gap-3">
          <i data-lucide="map" class="w-4 h-4 text-emerald-400"></i>
          <span>Bản Đồ Ngập (F02)</span>
        </div>
        <i data-lucide="chevron-right" class="w-3.5 h-3.5 text-slate-400 group-hover:translate-x-0.5 transition"></i>
      </a>

      <!-- Item 4: Phân Tích Kinh Tế (F03) -->
      <a href="#zone-economics" class="sidebar-link flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-300 font-medium transition">
        <i data-lucide="trending-down" class="w-4 h-4 text-rose-400"></i>
        <span>Phân tích kinh tế (F03)</span>
      </a>

      <!-- Item 5: Tối Ưu Logistics (F04) -->
      <a href="#tab-fleet" onclick="switchTab('tab-fleet')" class="sidebar-link flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-300 font-medium transition">
        <i data-lucide="truck" class="w-4 h-4 text-amber-400"></i>
        <span>Tối ưu Logistics (F04)</span>
      </a>

      <!-- Item 6: Phân Bổ Nguồn Lực (F05) -->
      <a href="#tab-resources" onclick="switchTab('tab-resources')" class="sidebar-link flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-300 font-medium transition">
        <i data-lucide="boxes" class="w-4 h-4 text-indigo-400"></i>
        <span>Phân bổ nguồn lực (F05)</span>
      </a>

      <!-- Item 7: AI Decision Assistant (F06) -->
      <a href="#zone-semantic-ai" onclick="document.getElementById('prompt-input').focus()" class="sidebar-link flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-300 font-medium transition">
        <i data-lucide="sparkles" class="w-4 h-4 text-blue-400"></i>
        <span>AI Decision Assistant (F06)</span>
      </a>

      <!-- Item 8: Kịch Bản Mô Phỏng (F07) -->
      <a href="#zone-sandbox" class="sidebar-link flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-300 font-medium transition">
        <i data-lucide="sliders" class="w-4 h-4 text-purple-400"></i>
        <span>Kịch bản mô phỏng (F07)</span>
      </a>

      <div class="text-[10px] font-bold text-slate-400 uppercase tracking-wider px-3 pt-4 mb-2">Hệ Thống & Báo Cáo</div>

      <!-- Item 9: Báo Cáo & Thống Kê -->
      <button onclick="openExportModal()" class="w-full sidebar-link flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-300 font-medium transition text-left">
        <i data-lucide="file-text" class="w-4 h-4 text-slate-400"></i>
        <span>Báo cáo & Thống kê</span>
      </button>

      <!-- Item 10: API Swagger -->
      <a href="/docs" target="_blank" class="sidebar-link flex items-center justify-between px-3 py-2.5 rounded-lg text-slate-300 font-medium transition">
        <div class="flex items-center gap-3">
          <i data-lucide="code-2" class="w-4 h-4 text-slate-400"></i>
          <span>API Swagger</span>
        </div>
        <i data-lucide="external-link" class="w-3 h-3 text-slate-400"></i>
      </a>
    </nav>

    <!-- Sidebar Bottom Skyline Photo (From Image 2 Reference) -->
    <div class="m-3 bg-[#0a1535] border border-blue-900/60 rounded-xl overflow-hidden shadow-2xl shrink-0">
      <div class="h-28 w-full overflow-hidden relative">
        <img src="/static/images/hcmc_skyline.jpg" alt="TP. Hồ Chí Minh Skyline" class="w-full h-full object-cover brightness-95 contrast-110" onerror="this.onerror=null; this.src='https://images.unsplash.com/photo-1583417319070-4a69db38a482?auto=format&fit=crop&w=400&q=80';" />
        <div class="absolute inset-0 bg-gradient-to-t from-[#0a1535] via-transparent to-transparent"></div>
      </div>
      <div class="p-2.5 text-center space-y-0.5">
        <div class="text-xs font-black text-white tracking-wide">TP. Hồ Chí Minh</div>
        <div class="text-[10px] text-slate-300 font-medium">Thành phố thông minh</div>
        <div class="text-[9px] text-slate-400">Chủ động ứng phó • Phát triển bền vững</div>
        <div class="text-[9px] text-cyan-400 font-mono font-bold pt-1 border-t border-blue-900/50">FEC 2.1.0 | HCMUTE 2026</div>
      </div>
    </div>
  </aside>

  <!-- ========================================================================= -->
  <!-- 2. MAIN WORKSPACE CONTENT CONTAINER (FLEX-1)                              -->
  <!-- ========================================================================= -->
  <div class="flex-1 flex flex-col min-w-0 bg-[#060b19]">

    <!-- TOP UTILITY COMMAND BAR -->
    <header class="border-b border-slate-800/90 bg-[#0a1128]/95 backdrop-blur h-16 flex items-center justify-between px-6 sticky top-0 z-30 shadow-lg">
      <div class="flex items-center space-x-3.5">
        <!-- Mobile Menu Trigger -->
        <div class="md:hidden">
          <a href="/datacenter" class="p-2 rounded-lg bg-slate-800 text-blue-400"><i data-lucide="database" class="w-4 h-4"></i></a>
        </div>
        <div>
          <div class="flex items-center gap-2">
            <h1 class="text-sm font-extrabold text-white tracking-wide flex items-center gap-2">
              FLOOD ECONOMIC COMMANDER
              <span class="text-xs font-semibold px-2 py-0.5 rounded bg-emerald-950 text-emerald-400 border border-emerald-800 flex items-center gap-1.5">
                <span class="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
                LIVE — QUẬN 7, TP.HCM
              </span>
            </h1>
          </div>
          <p class="text-[11px] text-slate-400">Trung Tâm Chỉ Huy Điều Hành Logistics & Tài Chính Ngập Lụt Đô Thị</p>
        </div>
      </div>

      <!-- Center Status & Timestamp -->
      <div class="hidden lg:flex items-center space-x-4 text-xs">
        <div class="flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-950/70 border border-emerald-700/60 text-emerald-400 font-semibold shadow-inner">
          <span class="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
          <span>Hệ thống hoạt động ổn định</span>
        </div>
        <div class="text-slate-400 flex items-center gap-1.5 font-mono text-[11px]">
          <i data-lucide="clock" class="w-3.5 h-3.5 text-blue-400"></i>
          <span id="live-clock">Cập nhật: 10/11/2026 14:32:17</span>
        </div>
      </div>

      <!-- Location Selector & Admin Profile (From Reference Design) -->
      <div class="hidden xl:flex items-center space-x-3 text-xs">
        <div class="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800/80 border border-slate-700 text-slate-200 font-semibold cursor-pointer hover:bg-slate-700 transition">
          <i data-lucide="map-pin" class="w-3.5 h-3.5 text-blue-400"></i>
          <span>TP. Hồ Chí Minh</span>
          <i data-lucide="chevron-down" class="w-3 h-3 text-slate-400 ml-1"></i>
        </div>
      </div>

      <!-- Right Header Quick Controls -->
      <div class="flex items-center space-x-3">
        <!-- Quick Refresh -->
        <button onclick="refreshDashboard()" title="Làm mới dữ liệu từ máy chủ" class="p-2 rounded-lg bg-slate-800/90 hover:bg-slate-700 border border-slate-700 text-slate-300 hover:text-white transition flex items-center gap-1.5 text-xs font-semibold shadow-sm">
          <i data-lucide="refresh-cw" class="w-3.5 h-3.5" id="refresh-icon"></i>
          <span class="hidden sm:inline">Làm mới</span>
        </button>

        <!-- Export Report Dropdown Button -->
        <button onclick="openExportModal()" class="px-3 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-bold text-xs shadow-lg shadow-indigo-600/25 flex items-center gap-1.5 transition">
          <i data-lucide="download" class="w-3.5 h-3.5"></i>
          <span>Xuất Báo Cáo</span>
        </button>

        <!-- User Role Profile Pill -->
        <div class="hidden sm:flex items-center gap-2 pl-3 border-l border-slate-800 text-xs">
          <div class="w-8 h-8 rounded-full bg-blue-600/80 border border-blue-400/50 flex items-center justify-center font-bold text-white text-[11px]">
            DISP
          </div>
          <div>
            <div class="font-bold text-slate-200 text-[11px] leading-tight">Trường Ca Q7</div>
            <div class="text-[10px] text-slate-400 font-mono">DISPATCHER / CFO</div>
          </div>
        </div>
      </div>
    </header>

    <!-- SCROLLABLE DASHBOARD WORKSPACE -->
    <main class="flex-1 p-5 space-y-5 max-w-[1720px] w-full mx-auto">

      <!-- ========================================================================= -->
      <!-- ZONE 1: SEMANTIC AI DIRECTIVE PROMPT BAR (F06)                            -->
      <!-- ========================================================================= -->
      <section id="zone-semantic-ai" class="bg-[#0c152e] border border-blue-900/50 rounded-xl p-4 shadow-xl">
        <div class="flex items-center justify-between mb-2">
          <div class="flex items-center gap-2 text-xs font-bold text-blue-400 uppercase tracking-wider">
            <i data-lucide="sparkles" class="w-4 h-4 text-amber-400"></i>
            Trợ Lý Ngữ Nghĩa Chỉ Huy (Semantic AI Compiler — F06)
          </div>
          <span class="text-[11px] text-slate-400 flex items-center gap-1.5">
            <span class="w-1.5 h-1.5 rounded-full bg-emerald-400"></span> Gemini Flash & Local Regex Engine
          </span>
        </div>

        <div class="flex flex-col sm:flex-row gap-2">
          <div class="relative flex-1">
            <input
              type="text"
              id="prompt-input"
              placeholder="Nhập khẩu lệnh tiếng Việt: 'Ưu tiên giao đơn hàng Bệnh viện Q7 trước 16h30, ngân sách 10 triệu, ngập quá 25cm dừng chờ...'"
              class="w-full bg-[#070d1e] border border-slate-700/80 rounded-lg px-4 py-2.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-blue-500 transition shadow-inner font-sans"
              onkeydown="if(event.key === 'Enter') executeSemanticPrompt(false)"
            />
            <button
              onclick="clearPrompt()"
              class="absolute right-3 top-2.5 text-slate-500 hover:text-slate-300 text-xs"
              title="Xóa"
            >✕</button>
          </div>
          <div class="flex gap-2">
            <button
              onclick="executeSemanticPrompt(false)"
              id="btn-compile"
              class="px-4 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold rounded-lg border border-slate-700 flex items-center gap-1.5 transition whitespace-nowrap shadow"
            >
              <i data-lucide="cpu" class="w-4 h-4 text-blue-400"></i> Biên Dịch
            </button>
            <button
              onclick="executeSemanticPrompt(true)"
              id="btn-execute-prompt"
              class="px-4 py-2.5 bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold rounded-lg shadow-lg shadow-blue-500/25 flex items-center gap-1.5 transition whitespace-nowrap"
            >
              <i data-lucide="play" class="w-4 h-4"></i> Thực Thi Lệnh
            </button>
          </div>
        </div>

        <!-- Quick Prompt Suggestions Chips -->
        <div class="flex flex-wrap items-center gap-2 mt-3 pt-3 border-t border-slate-800/80 text-xs">
          <span class="text-slate-400 text-[11px] font-medium">Gợi ý lệnh mẫu:</span>
          <button onclick="setPrompt('Ưu tiên giao đơn hàng Bệnh viện Quận 7 trước 16h30, cấp ngân sách tối đa 5 triệu đồng, ngập quá 25cm cho dừng chờ.')" class="px-2.5 py-1 rounded-full bg-slate-800/80 hover:bg-slate-700 text-slate-300 border border-slate-700/60 transition text-[11px]">
            🏥 Đơn Bệnh viện Q7 trước 16h30
          </button>
          <button onclick="setPrompt('Ưu tiên đơn hàng giá trị cao tại vùng ngập nặng, không vượt ngân sách 20 triệu.')" class="px-2.5 py-1 rounded-full bg-slate-800/80 hover:bg-slate-700 text-slate-300 border border-slate-700/60 transition text-[11px]">
            💎 Đơn giá trị cao (Ngân sách 20tr)
          </button>
          <button onclick="setPrompt('Điều phối máy bơm di động và nhân sự ứng cứu các kho xung yếu, trần ngân sách 15 triệu.')" class="px-2.5 py-1 rounded-full bg-slate-800/80 hover:bg-slate-700 text-slate-300 border border-slate-700/60 transition text-[11px]">
            🚒 Bơm di động & cứu hộ kho 15tr
          </button>
          <button onclick="setPrompt('Tình hình ngập sâu nguy hiểm, kích hoạt khẩn cấp hold and protect khóa toàn bộ xe xuất bến.')" class="px-2.5 py-1 rounded-full bg-rose-950/40 hover:bg-rose-900/40 text-rose-300 border border-rose-800/50 transition text-[11px]">
            ⛔ Khẩn cấp: Hold & Protect
          </button>
        </div>

        <!-- Directive Result Drawer / Banner -->
        <div id="ai-result-banner" class="hidden mt-3 p-3 bg-[#070d1e] border border-blue-500/30 rounded-lg text-xs space-y-1.5 shadow-inner">
          <div class="flex items-center justify-between">
            <div class="font-bold text-blue-400 flex items-center gap-1.5">
              <i data-lucide="check-circle" class="w-4 h-4 text-emerald-400"></i>
              <span id="ai-res-intent">LOGISTICS_DISPATCH_OVERRIDE</span>
            </div>
            <span id="ai-res-provenance" class="text-[10px] px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
              [RULE_BASED_FALLBACK]
            </span>
          </div>
          <p id="ai-res-explanation" class="text-slate-300 leading-relaxed"></p>
          <div id="ai-res-guardrails" class="text-[11px] text-emerald-400 flex items-center gap-1 font-medium">
            <i data-lucide="shield-check" class="w-3.5 h-3.5"></i> Đã vượt qua kiểm duyệt an toàn ngữ nghĩa và ngân sách.
          </div>
        </div>
      </section>

      <!-- ========================================================================= -->
      <!-- ZONE 2: 4 EXECUTIVE HIGHLIGHT KPI CARDS (WITH SPARKLINE CURVES)           -->
      <!-- ========================================================================= -->
      <section class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <!-- Card 1: Peak Flood Depth Nowcast -->
        <div class="bg-gradient-to-br from-[#0c1836] to-[#070d1e] border border-blue-900/60 rounded-xl p-4 shadow-xl relative overflow-hidden flex flex-col justify-between">
          <div class="flex items-start justify-between">
            <div>
              <span class="text-xs text-slate-400 font-medium">Mức độ ngập dự báo (max)</span>
              <div class="flex items-baseline gap-2 mt-1">
                <span class="text-2xl font-black text-white font-mono" id="kpi-peak-depth">38.5 cm</span>
                <span class="text-xs font-bold text-emerald-400 flex items-center">↓ 18%</span>
              </div>
              <span class="text-[10px] text-rose-400 font-semibold block mt-0.5" id="kpi-risk-badge">CẤP ĐỘ NGUY CẤP</span>
            </div>
            <div class="w-10 h-10 rounded-xl bg-blue-600/20 border border-blue-500/40 flex items-center justify-center text-blue-400 shadow">
              <i data-lucide="droplet" class="w-5 h-5"></i>
            </div>
          </div>
          <!-- Smooth SVG Sparkline Curve (Blue) -->
          <svg class="absolute right-3 bottom-12 w-24 h-10 text-cyan-400/25 pointer-events-none" viewBox="0 0 120 40" fill="none">
            <path d="M0 35 C 30 35, 45 10, 70 22 C 95 34, 105 12, 120 8" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>
            <path d="M0 35 C 30 35, 45 10, 70 22 C 95 34, 105 12, 120 8 L 120 40 L 0 40 Z" fill="currentColor" fill-opacity="0.1"/>
          </svg>
          <!-- Sparkline representation -->
          <div class="mt-3 pt-2 border-t border-slate-800/80 flex items-center justify-between text-[11px] text-slate-400">
            <span>Dự báo: 30 — 180 phút</span>
            <span class="text-blue-400 font-mono">Triều Phú An: +1.68m</span>
          </div>
        </div>

        <!-- Card 2: Optimized TEEL -->
        <div class="bg-gradient-to-br from-[#0c1836] to-[#070d1e] border border-amber-900/40 rounded-xl p-4 shadow-xl relative overflow-hidden flex flex-col justify-between">
          <div class="flex items-start justify-between">
            <div>
              <span class="text-xs text-slate-400 font-medium">TEEL sau tối ưu (F03)</span>
              <div class="flex items-baseline gap-2 mt-1">
                <span class="text-2xl font-black text-amber-300 font-mono" id="kpi-opt-teel">34.4 tr</span>
                <span class="text-xs font-bold text-emerald-400 flex items-center">↓ 81.5%</span>
              </div>
              <span class="text-[10px] text-slate-400 block mt-0.5">Tổn thất cơ sở: <span id="kpi-base-teel" class="text-rose-400 font-bold font-mono">186.2 tr</span></span>
            </div>
            <div class="w-10 h-10 rounded-xl bg-amber-600/20 border border-amber-500/40 flex items-center justify-center text-amber-400 shadow">
              <i data-lucide="coins" class="w-5 h-5"></i>
            </div>
          </div>
          <div class="mt-3 pt-2 border-t border-slate-800/80 flex items-center justify-between text-[11px] text-slate-400">
            <!-- Smooth SVG Sparkline Curve (Emerald) -->
          <svg class="absolute right-3 bottom-12 w-24 h-10 text-emerald-400/25 pointer-events-none" viewBox="0 0 120 40" fill="none">
            <path d="M0 38 C 25 38, 45 15, 75 25 C 100 35, 110 10, 120 5" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>
            <path d="M0 38 C 25 38, 45 15, 75 25 C 100 35, 110 10, 120 5 L 120 40 L 0 40 Z" fill="currentColor" fill-opacity="0.1"/>
          </svg>
          <span>Thiệt hại tránh được:</span>
            <span class="text-emerald-400 font-bold font-mono" id="kpi-avoided-loss">+151.8 tr</span>
          </div>
        </div>

        <!-- Card 3: Net Economic Benefit (NEB) & Mitigation Rate -->
        <div class="bg-gradient-to-br from-[#0c1836] to-[#070d1e] border border-indigo-900/50 rounded-xl p-4 shadow-xl relative overflow-hidden flex flex-col justify-between">
          <div class="flex items-start justify-between">
            <div>
              <span class="text-xs text-slate-400 font-medium">Lợi ích ròng (NEB) & Hiệu quả</span>
              <div class="flex items-baseline gap-2 mt-1">
                <span class="text-2xl font-black text-emerald-400 font-mono" id="kpi-neb">+150.1 tr</span>
                <span class="text-xs font-bold text-emerald-400 flex items-center">↑ 12.3%</span>
              </div>
              <span class="text-[10px] text-emerald-300 font-semibold block mt-0.5" id="kpi-savings-rate">Tiết kiệm 81.5%</span>
            </div>
            <div class="w-10 h-10 rounded-xl bg-indigo-600/20 border border-indigo-500/40 flex items-center justify-center text-indigo-400 shadow">
              <i data-lucide="shield-check" class="w-5 h-5"></i>
            </div>
          </div>
          <div class="mt-3 pt-2 border-t border-slate-800/80 flex items-center justify-between text-[11px] text-slate-400">
            <!-- Smooth SVG Sparkline Curve (Indigo) -->
          <svg class="absolute right-3 bottom-12 w-24 h-10 text-indigo-400/25 pointer-events-none" viewBox="0 0 120 40" fill="none">
            <path d="M0 30 C 35 30, 50 12, 80 18 C 100 24, 110 8, 120 4" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>
            <path d="M0 30 C 35 30, 50 12, 80 18 C 100 24, 110 8, 120 4 L 120 40 L 0 40 Z" fill="currentColor" fill-opacity="0.1"/>
          </svg>
          <span id="kpi-roi" class="text-amber-400 font-bold flex items-center gap-1 font-mono">
              <i data-lucide="zap" class="w-3.5 h-3.5"></i> ROI: 88.5x
            </span>
            <span class="text-slate-400 text-[10px]">Net Savings: 80.6%</span>
          </div>
        </div>

        <!-- Card 4: Logistics Optimization & Governance -->
        <div class="bg-gradient-to-br from-[#0c1836] to-[#070d1e] border border-emerald-900/40 rounded-xl p-4 shadow-xl relative overflow-hidden flex flex-col justify-between">
          <div class="flex items-start justify-between">
            <div>
              <span class="text-xs text-slate-400 font-medium">Tuyến logistics tối ưu (VRPTW)</span>
              <div class="flex items-baseline gap-2 mt-1">
                <span class="text-2xl font-black text-cyan-400 font-mono">6 xe / 12 đơn</span>
                <span class="text-xs font-bold text-cyan-400 flex items-center">↓ 25%</span>
              </div>
              <span id="kpi-approval-badge" class="inline-block px-2 py-0.5 rounded text-[10px] font-bold bg-amber-950 text-amber-400 border border-amber-800 mt-0.5">
                PENDING_APPROVAL
              </span>
            </div>
            <div class="w-10 h-10 rounded-xl bg-cyan-600/20 border border-cyan-500/40 flex items-center justify-center text-cyan-400 shadow">
              <i data-lucide="truck" class="w-5 h-5"></i>
            </div>
          </div>
          <div class="mt-3 pt-2 border-t border-slate-800/80 flex items-center justify-between text-[11px] text-slate-400">
            <!-- Smooth SVG Sparkline Curve (Amber) -->
          <svg class="absolute right-3 bottom-12 w-24 h-10 text-amber-400/25 pointer-events-none" viewBox="0 0 120 40" fill="none">
            <path d="M0 32 C 30 32, 55 18, 85 24 C 105 30, 112 12, 120 6" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>
            <path d="M0 32 C 30 32, 55 18, 85 24 C 105 30, 112 12, 120 6 L 120 40 L 0 40 Z" fill="currentColor" fill-opacity="0.1"/>
          </svg>
          <span id="kpi-approved-by">Chờ Trưởng Ca duyệt</span>
            <span class="text-emerald-400 font-bold text-[10px]">0 xe thủy kích</span>
          </div>
        </div>
      </section>

      <!-- ========================================================================= -->
      <!-- ZONE 3: DUAL STRATEGIC GIS & FORECAST / ALERTS VIEWPORTS                  -->
      <!-- ========================================================================= -->
      <section class="grid grid-cols-1 lg:grid-cols-12 gap-5">

        <!-- Left Column: Spatial GIS Strategic Map (8 cols) -->
        <div class="lg:col-span-8 bg-[#0a1228] border border-slate-800 rounded-xl p-4 shadow-xl flex flex-col">
          <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-3">
            <div class="flex items-center gap-2">
              <i data-lucide="map-pin" class="w-4 h-4 text-blue-400"></i>
              <h2 class="text-sm font-bold text-white tracking-wide">Bản Đồ Giám Sát & Điều Phối Tuyến Đường (GIS Layer)</h2>
            </div>

            <!-- View Switcher Tabs & Horizon Time-Slider -->
            <div class="flex items-center gap-2.5 flex-wrap">
              <!-- Mode Tabs -->
              <div class="bg-[#070d1e] border border-slate-700/80 rounded-lg p-0.5 flex text-xs">
                <button onclick="switchMapMode('REAL')" id="btn-mode-real" class="px-2.5 py-1 rounded text-[11px] font-bold bg-blue-600 text-white shadow">Thực tế</button>
                <button onclick="switchMapMode('PREDICT')" id="btn-mode-predict" class="px-2.5 py-1 rounded text-[11px] font-medium text-slate-400 hover:text-white">Dự báo</button>
                <button onclick="switchMapMode('SCENARIO')" id="btn-mode-scenario" class="px-2.5 py-1 rounded text-[11px] font-medium text-slate-400 hover:text-white">Kịch bản</button>
              </div>

              <!-- Horizon Time Slider -->
              <div class="bg-[#070d1e] border border-slate-700/80 rounded-lg p-0.5 flex gap-1 text-xs">
                <button onclick="setHorizon(30)" class="hz-btn px-2 py-0.5 rounded text-[11px] font-medium text-slate-400 hover:text-white" data-hz="30">+30m</button>
                <button onclick="setHorizon(60)" class="hz-btn px-2 py-0.5 rounded text-[11px] font-medium text-slate-400 hover:text-white" data-hz="60">+60m</button>
                <button onclick="setHorizon(90)" class="hz-btn px-2 py-0.5 rounded text-[11px] font-bold bg-blue-600 text-white" data-hz="90">+90m (Đỉnh)</button>
                <button onclick="setHorizon(120)" class="hz-btn px-2 py-0.5 rounded text-[11px] font-medium text-slate-400 hover:text-white" data-hz="120">+120m</button>
                <button onclick="setHorizon(180)" class="hz-btn px-2 py-0.5 rounded text-[11px] font-medium text-slate-400 hover:text-white" data-hz="180">+180m</button>
              </div>
            </div>
          </div>

          <!-- Leaflet Map Container -->
          <div class="relative w-full">
            <div id="tactical-map" class="tactical-map relative"></div>

            <!-- Locate / Re-center Floating Action Button -->
            <button onclick="recenterMap()" title="Định vị / Chuyển chế độ Quận 7 & Toàn TP" class="absolute top-[80px] left-[10px] z-[1000] w-[34px] h-[34px] rounded-md bg-white hover:bg-slate-100 border-2 border-slate-300 text-slate-800 flex items-center justify-center shadow-md transition">
              <i data-lucide="crosshair" class="w-4 h-4 text-cyan-400"></i>
            </button>

            <!-- Floating Overlay Legend Box (Inside Map Viewport as in Design Reference) -->
            <div class="absolute bottom-4 left-4 z-[400] bg-[#0c1630]/95 backdrop-blur-md border border-slate-700/80 rounded-xl p-3 shadow-2xl text-[11px] text-slate-200 pointer-events-auto min-w-[170px]">
              <div class="font-bold text-white mb-2 flex items-center justify-between">
                <span>Mức độ rủi ro ngập</span>
                <i data-lucide="chevron-down" class="w-3 h-3 text-slate-400"></i>
              </div>
              <div class="space-y-1.5">
                <div class="flex items-center gap-2"><span class="w-2.5 h-2.5 rounded-full bg-rose-600 pulse-marker"></span> <span>Rất cao (&gt; 50cm)</span></div>
                <div class="flex items-center gap-2"><span class="w-2.5 h-2.5 rounded-full bg-orange-500"></span> <span>Cao (30 - 50cm)</span></div>
                <div class="flex items-center gap-2"><span class="w-2.5 h-2.5 rounded-full bg-amber-400"></span> <span>Trung bình (10 - 30cm)</span></div>
                <div class="flex items-center gap-2"><span class="w-2.5 h-2.5 rounded-full bg-blue-500"></span> <span>Thấp (1 - 10cm)</span></div>
              </div>
            </div>
          </div>

          <!-- Map Legend Bar -->
          <div class="flex flex-wrap items-center justify-between text-[11px] text-slate-300 mt-3 pt-2.5 border-t border-slate-800">
            <div class="flex items-center gap-3.5 flex-wrap">
              <span class="text-slate-400 font-semibold">Mức độ rủi ro ngập:</span>
              <span class="flex items-center gap-1.5"><span class="w-3 h-3 rounded-full bg-rose-600 pulse-marker"></span> Rất cao (&gt;50cm)</span>
              <span class="flex items-center gap-1.5"><span class="w-3 h-3 rounded-full bg-orange-500"></span> Cao (30 - 50cm)</span>
              <span class="flex items-center gap-1.5"><span class="w-3 h-3 rounded-full bg-amber-400"></span> Trung bình (10 - 30cm)</span>
              <span class="flex items-center gap-1.5"><span class="w-3 h-3 rounded-full bg-emerald-500"></span> Thấp (&lt;10cm)</span>
            </div>
            <div class="flex items-center gap-3 text-slate-400">
              <span>🏭 3 Kho Bãi</span>
              <span>🚚 6 Xe Tải</span>
              <span class="text-emerald-400 font-bold">📍 Tuyến Reroute</span>
            </div>
          </div>
        </div>

        <!-- Right Column: 24h Nowcast Forecast Curve & Priority Alerts (4 cols) -->
        <div class="lg:col-span-4 space-y-5 flex flex-col justify-between">

          <!-- Panel 1: 24h Flood Nowcast Curve with 95% Confidence Interval -->
          <div class="bg-[#0a1228] border border-slate-800 rounded-xl p-4 shadow-xl flex-1 flex flex-col">
            <div class="flex items-center justify-between mb-2">
              <div class="flex items-center gap-2">
                <i data-lucide="line-chart" class="w-4 h-4 text-cyan-400"></i>
                <h3 class="text-xs font-bold text-white uppercase tracking-wider">Dự báo diễn biến ngập (24h tới)</h3>
              </div>
              <div class="flex items-center gap-2 text-[10px] text-slate-400">
                <span class="flex items-center gap-1"><span class="w-2 h-2 rounded-full bg-cyan-400"></span> Dự báo</span>
                <span class="flex items-center gap-1"><span class="w-2 h-2 rounded bg-cyan-600/30 border border-cyan-400/50"></span> CI 95%</span>
              </div>
            </div>
            <div class="h-36 relative w-full">
              <canvas id="forecast24hChart"></canvas>
            </div>
            <div class="text-[10px] text-slate-400 mt-2 pt-2 border-t border-slate-800/80 flex items-center justify-between">
              <span>Đỉnh ngập: <strong class="text-rose-400 font-mono">17:00 — 18:30 (42cm)</strong></span>
              <span>Rút an toàn: <strong class="text-emerald-400 font-mono">20:30 (12cm)</strong></span>
            </div>
          </div>

          <!-- Panel 2: Priority Alerts & Recommendations -->
          <div class="bg-[#0a1228] border border-slate-800 rounded-xl p-4 shadow-xl flex-1 flex flex-col">
            <div class="flex items-center justify-between mb-2.5">
              <div class="flex items-center gap-2">
                <i data-lucide="bell" class="w-4 h-4 text-amber-400"></i>
                <h3 class="text-xs font-bold text-white uppercase tracking-wider">Cảnh báo & Khuyến nghị</h3>
              </div>
              <span class="text-[11px] text-blue-400 hover:underline cursor-pointer">Xem tất cả →</span>
            </div>

            <div class="space-y-2 text-xs">
              <!-- Alert 1 (Critical Red) -->
              <div class="p-2.5 rounded-lg bg-rose-950/30 border border-rose-800/60 flex items-start gap-2.5">
                <i data-lucide="alert-octagon" class="w-4 h-4 text-rose-400 shrink-0 mt-0.5"></i>
                <div class="flex-1">
                  <div class="flex items-center justify-between">
                    <span class="font-bold text-rose-300 text-[11px]">Cảnh báo khẩn cấp (Ngập sâu)</span>
                    <span class="text-[10px] text-slate-400 font-mono">14:25</span>
                  </div>
                  <p class="text-[11px] text-slate-300 mt-0.5">Quận 7: Nguy cơ ngập cao (&gt;40cm) tại trục Huỳnh Tấn Phát từ 16h-18h30. Cấm xe tải nhẹ.</p>
                </div>
              </div>

              <!-- Alert 2 (Warning Amber) -->
              <div class="p-2.5 rounded-lg bg-amber-950/30 border border-amber-800/60 flex items-start gap-2.5">
                <i data-lucide="alert-triangle" class="w-4 h-4 text-amber-400 shrink-0 mt-0.5"></i>
                <div class="flex-1">
                  <div class="flex items-center justify-between">
                    <span class="font-bold text-amber-300 text-[11px]">Khuyến nghị phòng hộ kho</span>
                    <span class="text-[10px] text-slate-400 font-mono">14:20</span>
                  </div>
                  <p class="text-[11px] text-slate-300 mt-0.5">Kích hoạt 02 máy bơm di động và ưu tiên nâng pallet tầng 2 tại Tổng Kho Tân Thuận (DC-01).</p>
                </div>
              </div>

              <!-- Alert 3 (Info Blue) -->
              <div class="p-2.5 rounded-lg bg-blue-950/30 border border-blue-800/60 flex items-start gap-2.5">
                <i data-lucide="info" class="w-4 h-4 text-blue-400 shrink-0 mt-0.5"></i>
                <div class="flex-1">
                  <div class="flex items-center justify-between">
                    <span class="font-bold text-blue-300 text-[11px]">Thông tin khí tượng thủy văn</span>
                    <span class="text-[10px] text-slate-400 font-mono">14:15</span>
                  </div>
                  <p class="text-[11px] text-slate-300 mt-0.5">Mực nước trạm Phú An đạt đỉnh triều +1.68m, vũ lượng mưa tích lũy 3h đạt 85.0mm.</p>
                </div>
              </div>
            </div>
          </div>

        </div>
      </section>

      <!-- ========================================================================= -->
      <!-- ZONE 4: TRIPLE BOTTOM OPERATIONAL & DECISION SUPPORT PANELS               -->
      <!-- ========================================================================= -->
      <section class="grid grid-cols-1 lg:grid-cols-12 gap-5">

        <!-- Panel 4A: Financial Loss Comparison (Bar Chart) - 4 cols -->
        <div id="zone-economics" class="lg:col-span-4 bg-[#0a1228] border border-slate-800 rounded-xl p-4 shadow-xl flex flex-col justify-between">
          <div>
            <div class="flex items-center justify-between mb-2">
              <div class="flex items-center gap-2">
                <i data-lucide="bar-chart-3" class="w-4 h-4 text-emerald-400"></i>
                <h3 class="text-xs font-bold text-white uppercase tracking-wider">So Sánh Thiệt Hại Kinh Tế Vi Mô (VNĐ)</h3>
              </div>
              <span class="text-[10px] text-slate-400 font-mono">Cỗ Máy F03</span>
            </div>
            <div class="h-44 relative w-full">
              <canvas id="lossChart"></canvas>
            </div>
          </div>

          <!-- Financial Breakdown Table Summary -->
          <div class="grid grid-cols-3 gap-2 text-center text-xs mt-3 pt-3 border-t border-slate-800">
            <div class="bg-[#070d1e] p-2 rounded border border-slate-800">
              <span class="text-[10px] text-slate-400 block">Tỷ Suất ROI</span>
              <span class="font-bold text-amber-400 font-mono">88.5x</span>
            </div>
            <div class="bg-[#070d1e] p-2 rounded border border-slate-800">
              <span class="text-[10px] text-slate-400 block">Giảm Tổn Thất</span>
              <span class="font-bold text-emerald-400 font-mono">81.5%</span>
            </div>
            <div class="bg-[#070d1e] p-2 rounded border border-slate-800">
              <span class="text-[10px] text-slate-400 block">Chi Phí Can Thiệp</span>
              <span class="font-bold text-blue-400 font-mono">1.715 tr</span>
            </div>
          </div>
        </div>

        <!-- Panel 4B: Logistics & Resource Allocation Tabs - 5 cols -->
        <div class="lg:col-span-5 bg-[#0a1228] border border-slate-800 rounded-xl p-4 shadow-xl flex flex-col justify-between">
          <div>
            <!-- Tabs Navigation -->
            <div class="flex items-center justify-between border-b border-slate-800 pb-2 mb-3">
              <div class="flex items-center gap-2">
                <i data-lucide="list-checks" class="w-4 h-4 text-cyan-400"></i>
                <h3 class="text-xs font-bold text-white uppercase tracking-wider">Tối Ưu Vận Tải & Điều Phối Nguồn Lực</h3>
              </div>
              <div class="flex items-center gap-1 text-[11px]">
                <button onclick="switchTab('tab-fleet')" id="btn-tab-fleet" class="tab-btn px-2.5 py-1 rounded font-semibold text-blue-400 border-b-2 border-blue-500">Tuyến Xe</button>
                <button onclick="switchTab('tab-resources')" id="btn-tab-resources" class="tab-btn px-2.5 py-1 rounded font-medium text-slate-400 hover:text-white border-b-2 border-transparent">Máy Bơm</button>
                <button onclick="switchTab('tab-orders')" id="btn-tab-orders" class="tab-btn px-2.5 py-1 rounded font-medium text-slate-400 hover:text-white border-b-2 border-transparent">Đơn Hàng</button>
                <button onclick="switchTab('tab-audit')" id="btn-tab-audit" class="tab-btn px-2.5 py-1 rounded font-medium text-slate-400 hover:text-white border-b-2 border-transparent">Audit</button>
              </div>
            </div>

            <!-- Tab 1: Fleet Dispatch Plans -->
            <div id="tab-fleet" class="tab-content overflow-x-auto">
              <table class="w-full text-left text-xs">
                <thead>
                  <tr class="text-slate-400 border-b border-slate-800/80 pb-2 text-[11px]">
                    <th class="py-1.5">Mã Xe</th>
                    <th>Loại Xe</th>
                    <th>Chiến Lược</th>
                    <th>Giờ Xuất Bến</th>
                    <th>Lộ Trình / Đơn</th>
                    <th>Rủi Ro Thủy Kích</th>
                  </tr>
                </thead>
                <tbody id="fleet-table-body" class="divide-y divide-slate-800/50 text-slate-300 font-mono text-[11px]">
                  <!-- Populated dynamically via JS -->
                </tbody>
              </table>
            </div>

            <!-- Tab 2: Resource Allocation (Pumps & Barriers) -->
            <div id="tab-resources" class="tab-content hidden overflow-x-auto">
              <table class="w-full text-left text-xs">
                <thead>
                  <tr class="text-slate-400 border-b border-slate-800/80 pb-2 text-[11px]">
                    <th class="py-1.5">Kho Bãi</th>
                    <th>Giá Trị Tồn Kho</th>
                    <th>Máy Bơm Cấp</th>
                    <th>Nhân Lực</th>
                    <th>Tổn Thất Tránh Được</th>
                  </tr>
                </thead>
                <tbody id="resources-table-body" class="divide-y divide-slate-800/50 text-slate-300 font-mono text-[11px]">
                  <!-- Populated dynamically -->
                </tbody>
              </table>
            </div>

            <!-- Tab 3: Orders & SLA Monitoring -->
            <div id="tab-orders" class="tab-content hidden overflow-x-auto">
              <table class="w-full text-left text-xs">
                <thead>
                  <tr class="text-slate-400 border-b border-slate-800/80 pb-2 text-[11px]">
                    <th class="py-1.5">Mã Đơn</th>
                    <th>Điểm Giao</th>
                    <th>Giá Trị</th>
                    <th>Khung Giờ</th>
                    <th>Phạt SLA</th>
                    <th>Trạng Thái</th>
                  </tr>
                </thead>
                <tbody id="orders-table-body" class="divide-y divide-slate-800/50 text-slate-300 font-mono text-[11px]">
                  <!-- Populated dynamically -->
                </tbody>
              </table>
            </div>

            <!-- Tab 4: Audit Trail -->
            <div id="tab-audit" class="tab-content hidden overflow-x-auto">
              <table class="w-full text-left text-xs">
                <thead>
                  <tr class="text-slate-400 border-b border-slate-800/80 pb-2 text-[11px]">
                    <th class="py-1.5">Thời Gian</th>
                    <th>User</th>
                    <th>Hành Động</th>
                    <th>Trạng Thái</th>
                  </tr>
                </thead>
                <tbody id="audit-table-body" class="divide-y divide-slate-800/50 text-slate-300 font-mono text-[11px]">
                  <!-- Populated dynamically -->
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <!-- Panel 4C: System Health Radial Gauge & What-If Sandbox - 3 cols -->
        <div id="zone-sandbox" class="lg:col-span-3 bg-[#0a1228] border border-slate-800 rounded-xl p-4 shadow-xl flex flex-col justify-between">
          <!-- System Status Radial / Resources -->
          <!-- Circular 99.9% Radial Progress Gauge (From Reference Design) -->
          <div class="flex items-center gap-4 py-2 px-1 my-1 bg-[#070d1e]/80 border border-slate-800/80 rounded-xl">
            <div class="relative w-16 h-16 shrink-0 flex items-center justify-center">
              <svg class="w-16 h-16 transform -rotate-90">
                <circle cx="32" cy="32" r="26" stroke="#1e293b" stroke-width="5" fill="transparent" />
                <circle cx="32" cy="32" r="26" stroke="#10b981" stroke-width="5" stroke-dasharray="163" stroke-dashoffset="2" stroke-linecap="round" fill="transparent" />
              </svg>
              <div class="absolute text-center">
                <span class="text-xs font-black text-white font-mono">99.9%</span>
              </div>
            </div>
            <div>
              <div class="text-xs font-extrabold text-white">Sẵn sàng vận hành</div>
              <div class="text-[10px] text-emerald-400 font-medium">Hạ tầng & nhân lực thông suốt</div>
            </div>
          </div>
          <div>
            <div class="flex items-center justify-between mb-2">
              <div class="flex items-center gap-1.5 text-xs font-bold text-white uppercase tracking-wider">
                <i data-lucide="gauge" class="w-4 h-4 text-indigo-400"></i>
                <span>Trạng Thái Hệ Thống</span>
              </div>
              <span class="text-[10px] text-emerald-400 font-bold bg-emerald-950/70 border border-emerald-800/80 px-2 py-0.5 rounded">99.9% SẴN SÀNG</span>
            </div>

            <div class="space-y-1.5 text-[11px] text-slate-300 my-2">
              <div class="flex justify-between py-1 border-b border-slate-800/60">
                <span class="text-slate-400 flex items-center gap-1.5"><i data-lucide="fuel" class="w-3.5 h-3.5 text-blue-400"></i> Máy bơm sẵn sàng:</span>
                <strong class="text-white font-mono">18 / 20</strong>
              </div>
              <div class="flex justify-between py-1 border-b border-slate-800/60">
                <span class="text-slate-400 flex items-center gap-1.5"><i data-lucide="warehouse" class="w-3.5 h-3.5 text-indigo-400"></i> Kho hàng ưu tiên:</span>
                <strong class="text-white font-mono">3 / 5</strong>
              </div>
              <div class="flex justify-between py-1 border-b border-slate-800/60">
                <span class="text-slate-400 flex items-center gap-1.5"><i data-lucide="users" class="w-3.5 h-3.5 text-emerald-400"></i> Nhân lực ứng cứu:</span>
                <strong class="text-white font-mono">120</strong>
              </div>
            </div>
          </div>

          <!-- Sandbox Quick Scenario Control (F07) -->
          <div class="mt-2 pt-2 border-t border-slate-800">
            <div class="flex items-center justify-between mb-2">
              <span class="text-xs font-bold text-white flex items-center gap-1.5">
                <i data-lucide="sliders" class="w-3.5 h-3.5 text-purple-400"></i> Sandbox Kịch Bản (F07)
              </span>
              <span class="text-[10px] text-indigo-400 font-semibold cursor-pointer hover:underline" onclick="openScenarioCompareModal()">
                So Sánh Ma Trận →
              </span>
            </div>

            <div class="space-y-2 text-xs">
              <select id="scenario-select" onchange="onScenarioSelectChange()" class="w-full bg-[#070d1e] border border-slate-700/80 rounded px-2.5 py-1.5 text-slate-200 text-xs focus:outline-none focus:border-blue-500">
                <option value="PRESET_Q7_HISTORIC_TIDE">Triều Cường 20/10/2023 (1.68m, 85mm)</option>
                <option value="PRESET_Q7_EXTREME_COMBO">Mưa Cực Đoan (1.80m, 150mm)</option>
                <option value="PRESET_Q7_BUDGET_AUSTERITY">Cắt Giảm Ngân Sách (1.65m, 2tr)</option>
              </select>

              <div class="grid grid-cols-3 gap-1.5 text-[10px] text-center font-mono">
                <div class="bg-[#070d1e] p-1.5 rounded border border-slate-800">
                  <span class="text-slate-400 block text-[9px]">Mưa:</span>
                  <span class="font-bold text-blue-400" id="sb-rain">85.0 mm</span>
                </div>
                <div class="bg-[#070d1e] p-1.5 rounded border border-slate-800">
                  <span class="text-slate-400 block text-[9px]">Triều:</span>
                  <span class="font-bold text-blue-400" id="sb-tide">1.68 m</span>
                </div>
                <div class="bg-[#070d1e] p-1.5 rounded border border-slate-800">
                  <span class="text-slate-400 block text-[9px]">Ngân Sách:</span>
                  <span class="font-bold text-blue-400" id="sb-budget">10.0 tr</span>
                </div>
              </div>

              <button onclick="runScenarioSimulation()" id="btn-run-sim" class="w-full py-2 bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white font-bold text-xs rounded-lg shadow-lg flex items-center justify-center gap-1.5 transition">
                <i data-lucide="play-circle" class="w-4 h-4"></i> Chạy Mô Phỏng Toàn Trình
              </button>
            </div>
          </div>
        </div>

      </section>

      <!-- ========================================================================= -->
      <!-- ZONE 5: STICKY HUMAN-IN-THE-LOOP GOVERNANCE & ACTION BAR                  -->
      <!-- ========================================================================= -->
      <section class="bg-[#0c152e] border border-slate-700/80 rounded-xl p-4 shadow-2xl flex flex-col sm:flex-row items-center justify-between gap-4 sticky bottom-4 z-40 backdrop-blur-md">
        <div class="flex items-center gap-3">
          <div class="w-10 h-10 rounded-lg bg-indigo-900/60 border border-indigo-700/50 flex items-center justify-center text-indigo-400 font-bold">
            <i data-lucide="shield-alert" class="w-5 h-5"></i>
          </div>
          <div>
            <div class="text-sm font-bold text-white flex items-center gap-2">
              CỔNG PHÊ DUYỆT ĐIỀU HÀNH (HUMAN-IN-THE-LOOP GOVERNANCE)
              <span id="gov-status-pill" class="text-[10px] px-2 py-0.5 rounded bg-amber-950 text-amber-400 border border-amber-800 font-semibold">
                CHỜ PHÊ DUYỆT
              </span>
            </div>
            <p class="text-xs text-slate-400">Yêu cầu chữ ký điện tử và xác nhận của Trưởng Ca / CFO trước khi điều xe thực tế.</p>
          </div>
        </div>

        <div class="flex items-center gap-2.5 flex-wrap">
          <!-- Approve Button -->
          <button
            onclick="openApprovalModal('APPROVE')"
            id="btn-approve"
            class="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs rounded-lg shadow-lg shadow-emerald-600/25 flex items-center gap-1.5 transition"
          >
            <i data-lucide="check" class="w-4 h-4"></i> Phê Duyệt Phương Án
          </button>

          <!-- Execute Button -->
          <button
            onclick="openApprovalModal('EXECUTE')"
            id="btn-execute-plan"
            class="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white font-bold text-xs rounded-lg shadow-lg shadow-blue-600/25 flex items-center gap-1.5 transition"
          >
            <i data-lucide="send" class="w-4 h-4"></i> Triển Khai Thực Địa
          </button>

          <!-- Reject Button -->
          <button
            onclick="openApprovalModal('REJECT')"
            id="btn-reject"
            class="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-rose-400 border border-slate-700 hover:border-rose-800/80 font-bold text-xs rounded-lg flex items-center gap-1.5 transition"
          >
            <i data-lucide="x" class="w-4 h-4"></i> Từ Chối / Sửa
          </button>

          <!-- Contingency Hold & Protect Button -->
          <button
            onclick="triggerEmergencyHoldAndProtect()"
            id="btn-hold-protect"
            class="px-4 py-2 bg-rose-600 hover:bg-rose-500 text-white font-bold text-xs rounded-lg shadow-lg shadow-rose-600/25 flex items-center gap-1.5 transition"
          >
            <i data-lucide="shield-ban" class="w-4 h-4"></i> Hold & Protect
          </button>
        </div>
      </section>

    </main>

  </div>

  <!-- ========================================================================= -->
  <!-- MODALS SECTION                                                            -->
  <!-- ========================================================================= -->

  <!-- Modal 1: Approval / Action Confirmation Modal -->
  <div id="approval-modal" class="hidden fixed inset-0 z-[9999] bg-black/80 backdrop-blur-md flex items-center justify-center p-4" style="z-index: 9999;">
    <div class="bg-[#0f172a] border border-slate-700 rounded-xl max-w-md w-full p-6 shadow-2xl space-y-4">
      <div class="flex items-center justify-between border-b border-slate-800 pb-3">
        <h3 id="modal-approval-title" class="text-sm font-bold text-white flex items-center gap-2">
          <i data-lucide="check-circle" class="w-4 h-4 text-emerald-400"></i> Xác Nhận Phê Duyệt
        </h3>
        <button onclick="closeApprovalModal()" class="text-slate-400 hover:text-white">✕</button>
      </div>
      <p id="modal-approval-desc" class="text-xs text-slate-300 leading-relaxed"></p>
      <div>
        <label class="text-xs text-slate-400 block mb-1">Ghi chú điều hành / Lý do:</label>
        <textarea id="modal-notes" rows="3" placeholder="Nhập ghi chú hoặc căn cứ phê duyệt..." class="w-full bg-[#070d1e] border border-slate-700 rounded p-2.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-blue-500 font-sans"></textarea>
      </div>
      <div class="flex justify-end gap-2 pt-2">
        <button onclick="closeApprovalModal()" class="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold rounded">Hủy</button>
        <button onclick="confirmApprovalAction()" id="btn-modal-confirm" class="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold rounded shadow transition">Xác Nhận</button>
      </div>
    </div>
  </div>

  <!-- Modal 2: Scenario Comparison Matrix Modal -->
  <div id="compare-modal" class="hidden fixed inset-0 z-[9999] bg-black/80 backdrop-blur-md flex items-center justify-center p-4" style="z-index: 9999;">
    <div class="bg-[#0f172a] border border-slate-700 rounded-xl max-w-4xl w-full p-6 shadow-2xl space-y-4 max-h-[90vh] overflow-y-auto">
      <div class="flex items-center justify-between border-b border-slate-800 pb-3">
        <h3 class="text-sm font-bold text-white flex items-center gap-2">
          <i data-lucide="git-compare" class="w-4 h-4 text-indigo-400"></i> Ma Trận So Sánh Đa Kịch Bản (What-If Matrix)
        </h3>
        <button onclick="closeScenarioCompareModal()" class="text-slate-400 hover:text-white">✕</button>
      </div>
      <div id="compare-matrix-content" class="text-xs space-y-4">
        <div class="text-center py-6 text-slate-400">Đang chuẩn bị ma trận đối chuẩn đa kịch bản...</div>
      </div>
      <div class="flex justify-end pt-2">
        <button onclick="closeScenarioCompareModal()" class="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold rounded">Đóng</button>
      </div>
    </div>
  </div>

    <!-- Modal 3: Export Reports Modal -->
  <div id="export-modal" onclick="if(event.target === this) closeExportModal()" class="hidden fixed inset-0 z-[9999] bg-black/85 backdrop-blur-md flex items-center justify-center p-4">
    <div class="bg-[#0c1630] border-2 border-indigo-500/60 rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-4 text-slate-100 relative">
      <div class="flex items-center justify-between border-b border-slate-700/80 pb-3.5">
        <div>
          <h3 class="text-sm font-black text-white flex items-center gap-2 uppercase tracking-wide">
            <i data-lucide="file-check-2" class="w-5 h-5 text-indigo-400"></i> Xuất Báo Cáo Kết Quả Điều Hành (F08)
          </h3>
          <p class="text-[11px] text-slate-400 mt-0.5">Tổng hợp kết quả xử lý từ 8 phân hệ theo chuẩn NCKH & Kiểm toán</p>
        </div>
        <button onclick="closeExportModal()" class="w-7 h-7 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-400 hover:text-white flex items-center justify-center text-sm transition">✕</button>
      </div>

      <div class="space-y-3 text-xs">
        <!-- Option 1: Executive Audit Report (Highlighted Primary Action) -->
        <a id="link-export-html" href="/api/v1/reports/export/executive-html" target="_blank" onclick="setTimeout(closeExportModal, 500)" class="block p-3.5 bg-gradient-to-r from-blue-900/60 to-indigo-900/60 hover:from-blue-800/70 hover:to-indigo-800/70 border border-blue-400/40 rounded-xl transition group shadow-lg">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2.5">
              <div class="w-9 h-9 rounded-lg bg-blue-600 text-white flex items-center justify-center shadow shrink-0">
                <i data-lucide="printer" class="w-5 h-5"></i>
              </div>
              <div>
                <div class="font-extrabold text-blue-200 text-xs flex items-center gap-2">
                  <span>Báo Cáo Tài Chính Kiểm Toán (Print / PDF)</span>
                  <span class="text-[9px] px-1.5 py-0.5 bg-emerald-600 text-white rounded font-bold">KHUYÊN DÙNG</span>
                </div>
                <div class="text-[11px] text-slate-300 mt-0.5 leading-relaxed">
                  Bản in chuẩn A4: Đầy đủ đồ thị SVG, bản đồ thu nhỏ, phân rã chi phí vi mô, kế hoạch điều vận 6 xe và chữ ký điện tử CFO/Dispatcher.
                </div>
              </div>
            </div>
            <i data-lucide="external-link" class="w-4 h-4 text-blue-300 group-hover:translate-x-0.5 transition shrink-0 ml-2"></i>
          </div>
        </a>

        <!-- Option 2: Fleet Routes CSV -->
        <a id="link-export-routes-csv" href="/api/v1/reports/export/routes-csv" download class="block p-3 bg-[#070d1e] hover:bg-slate-800/90 border border-slate-700/80 rounded-xl transition group">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2.5">
              <div class="w-8 h-8 rounded-lg bg-emerald-950 text-emerald-400 border border-emerald-800 flex items-center justify-center shrink-0">
                <i data-lucide="file-spreadsheet" class="w-4 h-4"></i>
              </div>
              <div>
                <div class="font-bold text-emerald-300 text-xs">Kế Hoạch Lộ Trình Đội Xe (CSV)</div>
                <div class="text-[11px] text-slate-400 mt-0.5">Lộ trình chi tiết 6 phương tiện, điểm đến, giờ xuất bến và chiến lược né ngập</div>
              </div>
            </div>
            <i data-lucide="download" class="w-4 h-4 text-slate-400 group-hover:text-white transition shrink-0"></i>
          </div>
        </a>

        <!-- Option 3: Economics Ledger CSV -->
        <a id="link-export-ledger-csv" href="/api/v1/reports/export/economics-csv" download class="block p-3 bg-[#070d1e] hover:bg-slate-800/90 border border-slate-700/80 rounded-xl transition group">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2.5">
              <div class="w-8 h-8 rounded-lg bg-blue-950 text-blue-400 border border-blue-800 flex items-center justify-center shrink-0">
                <i data-lucide="coins" class="w-4 h-4"></i>
              </div>
              <div>
                <div class="font-bold text-blue-300 text-xs">Sổ Cái Hạch Toán Kinh Tế Vi Mô (CSV)</div>
                <div class="text-[11px] text-slate-400 mt-0.5">Toàn bộ chỉ số tài chính TEEL Baseline, TEEL Opt, Avoided Loss, NEB và ROI</div>
              </div>
            </div>
            <i data-lucide="download" class="w-4 h-4 text-slate-400 group-hover:text-white transition shrink-0"></i>
          </div>
        </a>
      </div>

      <div class="flex items-center justify-between pt-3 border-t border-slate-800/80 text-[11px] text-slate-400">
        <span>Nhấn <strong>Esc</strong> hoặc click ra ngoài để đóng</span>
        <button onclick="closeExportModal()" class="px-4 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold rounded-lg border border-slate-700 transition">Đóng</button>
      </div>
    </div>
  </div>

  <!-- ========================================================================= -->
  <!-- JAVASCRIPT BUSINESS & INTERACTION LOGIC                                   -->
  <!-- ========================================================================= -->
  <script>
    // State
    let currentRunId = null;
    let currentScenarioId = null;
    let currentApprovalAction = 'APPROVE';
    let currentHorizon = 90;
    let map = null;
    let markersLayer = null;
    let routesLayer = null;
    let lossChart = null;
    let forecastChart = null;

    // District 7 Geo Coordinates
    const Q7_CENTER = [10.7380, 106.7250];

    document.addEventListener("DOMContentLoaded", () => {
      lucide.createIcons();
      initMap();
      initChart();
      initForecastChart();
      loadDashboardData();
      startLiveClock();
    });

    function startLiveClock() {
      const clockEl = document.getElementById('live-clock');
      setInterval(() => {
        const now = new Date();
        const d = String(now.getDate()).padStart(2, '0');
        const m = String(now.getMonth() + 1).padStart(2, '0');
        const y = now.getFullYear();
        const h = String(now.getHours()).padStart(2, '0');
        const mi = String(now.getMinutes()).padStart(2, '0');
        const s = String(now.getSeconds()).padStart(2, '0');
        if (clockEl) {
          clockEl.innerText = `Cập nhật: ${d}/${m}/${y} ${h}:${mi}:${s}`;
        }
      }, 1000);
    }

        let isZoomedOverview = false;
    function recenterMap() {
      if (!map) return;
      if (!isZoomedOverview) {
        map.setView([10.7800, 106.7100], 12);
        isZoomedOverview = true;
      } else {
        map.setView(Q7_CENTER, 13);
        isZoomedOverview = false;
      }
    }

    function initMap() {
      // Centered on Ho Chi Minh City overview as in Image 1
      map = L.map('tactical-map', { zoomControl: false }).setView([10.8000, 106.7050], 12);

      // Layer 1: High-Resolution Satellite Aerial Photography (Esri World Imagery)
      L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
        attribution: '&copy; Esri, Maxar, Earthstar Geographics',
        maxZoom: 18
      }).addTo(map);

      // Layer 2: Boundaries, Road Network and District Places Labels (Overlay)
      L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}', {
        maxZoom: 18,
        opacity: 0.95
      }).addTo(map);

      // Add Zoom Control at top-left
      L.control.zoom({ position: 'topleft' }).addTo(map);

      markersLayer = L.layerGroup().addTo(map);
      routesLayer = L.layerGroup().addTo(map);

      // Render markers immediately on load so map displays tactical points right away
      renderTacticalMapLocations();

      // Ensure proper Leaflet container sizing
      setTimeout(() => {
        if (map) map.invalidateSize();
      }, 300);
    }

    function switchMapMode(mode) {
      document.getElementById('btn-mode-real').className = mode === 'REAL' ? 'px-2.5 py-1 rounded text-[11px] font-bold bg-blue-600 text-white shadow' : 'px-2.5 py-1 rounded text-[11px] font-medium text-slate-400 hover:text-white';
      document.getElementById('btn-mode-predict').className = mode === 'PREDICT' ? 'px-2.5 py-1 rounded text-[11px] font-bold bg-blue-600 text-white shadow' : 'px-2.5 py-1 rounded text-[11px] font-medium text-slate-400 hover:text-white';
      document.getElementById('btn-mode-scenario').className = mode === 'SCENARIO' ? 'px-2.5 py-1 rounded text-[11px] font-bold bg-blue-600 text-white shadow' : 'px-2.5 py-1 rounded text-[11px] font-medium text-slate-400 hover:text-white';
      renderTacticalMapLocations();
    }

    function initForecastChart() {
      const ctx = document.getElementById('forecast24hChart').getContext('2d');
      forecastChart = new Chart(ctx, {
        type: 'line',
        data: {
          labels: ['14h', '16h', '17h', '18h', '20h', '22h', '00h', '02h', '04h', '06h', '08h'],
          datasets: [
            {
              label: 'Giới Hạn Trên (CI 95%)',
              data: [18, 28, 44, 46, 35, 26, 18, 12, 8, 5, 4],
              borderColor: 'transparent',
              backgroundColor: 'rgba(56, 189, 248, 0.12)',
              fill: '+1',
              pointRadius: 0,
              tension: 0.35
            },
            {
              label: 'Độ Sâu Dự Báo (cm)',
              data: [15, 24, 38.5, 42, 30, 20, 14, 9, 5, 3, 2],
              borderColor: '#38bdf8',
              backgroundColor: 'rgba(56, 189, 248, 0.25)',
              borderWidth: 2,
              pointBackgroundColor: '#ffffff',
              pointBorderColor: '#0284c7',
              pointRadius: 3,
              tension: 0.35
            },
            {
              label: 'Giới Hạn Dưới (CI 95%)',
              data: [12, 20, 32, 36, 24, 15, 10, 6, 2, 0, 0],
              borderColor: 'transparent',
              backgroundColor: 'transparent',
              pointRadius: 0,
              tension: 0.35
            }
          ]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.dataset.label}: ${ctx.raw} cm`
              }
            }
          },
          scales: {
            y: {
              beginAtZero: true,
              grid: { color: 'rgba(255, 255, 255, 0.04)' },
              ticks: { color: '#64748b', font: { size: 9 }, stepSize: 15 }
            },
            x: {
              grid: { display: false },
              ticks: { color: '#94a3b8', font: { size: 9 } }
            }
          }
        }
      });
    }

    function initChart() {
      const ctx = document.getElementById('lossChart').getContext('2d');
      lossChart = new Chart(ctx, {
        type: 'bar',
        data: {
          labels: ['TEEL Cơ Sở (Base)', 'Sau Tối Ưu (Opt)', 'Lợi Ích Ròng (NEB)'],
          datasets: [{
            label: 'Triệu VNĐ',
            data: [186.2, 34.4, 150.1],
            backgroundColor: [
              'rgba(244, 63, 94, 0.8)',
              'rgba(59, 130, 246, 0.8)',
              'rgba(16, 185, 129, 0.85)',
            ],
            borderColor: [
              '#f43f5e',
              '#3b82f6',
              '#10b981',
            ],
            borderWidth: 1.5,
            borderRadius: 6
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.raw} Triệu VNĐ`
              }
            }
          },
          scales: {
            y: {
              beginAtZero: true,
              grid: { color: 'rgba(255, 255, 255, 0.05)' },
              ticks: { color: '#94a3b8', font: { size: 10 } }
            },
            x: {
              grid: { display: false },
              ticks: { color: '#cbd5e1', font: { size: 11, weight: 'bold' } }
            }
          }
        }
      });
    }

    async function loadDashboardData() {
      try {
        const res = await fetch('/api/v1/dashboard/metrics');
        const data = await res.json();
        if ((data.status === 'success' || data.status === 'SUCCESS') && data.data) {
          renderDashboard(data.data);
        }
      } catch (err) {
        console.error("Lỗi khi tải dữ liệu dashboard:", err);
      }
      loadAuditLogs();
      loadFleetAndOrders();
    }

    function renderDashboard(metrics) {
      // 1. KPI Cards
      document.getElementById('kpi-peak-depth').innerText = `${metrics.flood_risk_kpi.peak_depth_cm} cm`;
      document.getElementById('kpi-risk-badge').innerText = metrics.flood_risk_kpi.risk_tier;

      const baseTeel = (metrics.economics_kpi.baseline_teel_vnd / 1_000_000).toFixed(1);
      const optTeel = (metrics.economics_kpi.optimized_teel_vnd / 1_000_000).toFixed(1);
      const avoided = (metrics.economics_kpi.gross_avoided_loss_vnd / 1_000_000).toFixed(1);
      const neb = (metrics.economics_kpi.net_economic_benefit_vnd / 1_000_000).toFixed(1);

      document.getElementById('kpi-base-teel').innerText = `${baseTeel} tr`;
      document.getElementById('kpi-opt-teel').innerText = `${optTeel} tr`;
      document.getElementById('kpi-avoided-loss').innerText = `+${avoided} tr`;
      document.getElementById('kpi-neb').innerText = `${neb} tr`;
      document.getElementById('kpi-roi').innerHTML = `<i data-lucide="zap" class="w-3.5 h-3.5"></i> ROI: ${metrics.economics_kpi.roi_multiplier}`;
      document.getElementById('kpi-savings-rate').innerText = `Tiết kiệm ${metrics.economics_kpi.gross_savings_rate_percent.toFixed(1)}%`;

      // Update Chart
      if (lossChart) {
        lossChart.data.datasets[0].data = [parseFloat(baseTeel), parseFloat(optTeel), parseFloat(neb)];
        lossChart.update();
      }

      // Latest Run & Approval Status
      if (metrics.latest_optimization) {
        currentRunId = metrics.latest_optimization.run_id;
        const appStatus = metrics.latest_optimization.approval_status || 'PENDING_APPROVAL';
        const badge = document.getElementById('kpi-approval-badge');
        const govPill = document.getElementById('gov-status-pill');

        badge.innerText = appStatus;
        govPill.innerText = appStatus;

        if (appStatus === 'APPROVED') {
          badge.className = "inline-block px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-950 text-emerald-400 border border-emerald-800";
          govPill.className = "text-[10px] px-2 py-0.5 rounded bg-emerald-950 text-emerald-400 border border-emerald-800 font-semibold";
        } else if (appStatus === 'EXECUTED') {
          badge.className = "inline-block px-2 py-0.5 rounded text-[10px] font-bold bg-blue-950 text-blue-400 border border-blue-800";
          govPill.className = "text-[10px] px-2 py-0.5 rounded bg-blue-950 text-blue-400 border border-blue-800 font-semibold";
        } else if (appStatus === 'REJECTED') {
          badge.className = "inline-block px-2 py-0.5 rounded text-[10px] font-bold bg-rose-950 text-rose-400 border border-rose-800";
          govPill.className = "text-[10px] px-2 py-0.5 rounded bg-rose-950 text-rose-400 border border-rose-800 font-semibold";
        } else {
          badge.className = "inline-block px-2 py-0.5 rounded text-[10px] font-bold bg-amber-950 text-amber-400 border border-amber-800";
          govPill.className = "text-[10px] px-2 py-0.5 rounded bg-amber-950 text-amber-400 border border-amber-800 font-semibold";
        }

        if (metrics.latest_optimization.approved_by) {
          document.getElementById('kpi-approved-by').innerText = `Duyệt bởi: ${metrics.latest_optimization.approved_by}`;
        }
      }

      // Render Map Markers
      renderTacticalMapLocations();
      lucide.createIcons();
    }

    async function renderTacticalMapLocations() {
      if (!markersLayer || !routesLayer) return;
      markersLayer.clearLayers();
      routesLayer.clearLayers();

      // =========================================================================
      // A. MULTI-TIER VIBRANT FLOOD RISK PLUMES / HEATMAP (FROM IMAGE 1)
      // =========================================================================
      const floodPlumes = [
        // 1. Core Danger Zone: District 7 (Huỳnh Tấn Phát, Kênh Tẻ, Cầu Phú Xuân)
        { lat: 10.7320, lng: 106.7320, r_blue: 3800, r_yellow: 2600, r_orange: 1700, r_red: 950 },
        // 2. Core Danger Zone: Thủ Đức (Hiệp Bình Chánh, ven sông Sài Gòn)
        { lat: 10.8400, lng: 106.7500, r_blue: 3400, r_yellow: 2300, r_orange: 1500, r_red: 850 },
        // 3. Middle Flood Zone: Bình Thạnh (Thanh Đa, ven kênh Nhiêu Lộc)
        { lat: 10.8050, lng: 106.7150, r_blue: 2800, r_yellow: 1900, r_orange: 1200, r_red: 600 },
        // 4. Moderate Flood Zone: Tân Bình / Quận 12 (Tham Lương)
        { lat: 10.8200, lng: 106.6500, r_blue: 3200, r_yellow: 2000, r_orange: 900, r_red: 0 }
      ];

      floodPlumes.forEach(p => {
        // Outer Blue Wave (Thấp 1 - 10cm)
        if (p.r_blue > 0) {
          L.circle([p.lat, p.lng], {
            radius: p.r_blue,
            fillColor: '#38bdf8',
            fillOpacity: 0.38,
            stroke: false
          }).addTo(markersLayer);
        }
        // Middle Yellow Ring (Trung bình 10 - 30cm)
        if (p.r_yellow > 0) {
          L.circle([p.lat, p.lng], {
            radius: p.r_yellow,
            fillColor: '#eab308',
            fillOpacity: 0.50,
            stroke: false
          }).addTo(markersLayer);
        }
        // Inner Orange Ring (Cao 30 - 50cm)
        if (p.r_orange > 0) {
          L.circle([p.lat, p.lng], {
            radius: p.r_orange,
            fillColor: '#f97316',
            fillOpacity: 0.65,
            stroke: false
          }).addTo(markersLayer);
        }
        // Core Red Area (Rất cao > 50cm)
        if (p.r_red > 0) {
          L.circle([p.lat, p.lng], {
            radius: p.r_red,
            fillColor: '#ef4444',
            fillOpacity: 0.78,
            stroke: false,
            className: 'pulse-marker'
          }).addTo(markersLayer);
        }
      });

      // =========================================================================
      // B. DISTRICT LABELS (MATCHING IMAGE 1 EXACTLY)
      // =========================================================================
      const districts = [
        { name: "Quận 12", lat: 10.8550, lng: 106.6450, dot: "#14b8a6" },
        { name: "Tân Bình", lat: 10.8010, lng: 106.6550, dot: "#38bdf8", isBigDot: true },
        { name: "Bình Thạnh", lat: 10.8030, lng: 106.7080, dot: "#eab308" },
        { name: "Thủ Đức", lat: 10.8420, lng: 106.7550, dot: "#f97316" },
        { name: "Quận 1", lat: 10.7750, lng: 106.6980, dot: "#ffffff" },
        { name: "Quận 7", lat: 10.7340, lng: 106.7219, dot: "#ef4444", isPulse: true }
      ];

      districts.forEach(d => {
        const dIcon = L.divIcon({
          html: `<div style="background:rgba(10,18,38,0.92); border:1.5px solid rgba(56,189,248,0.5); color:#ffffff; border-radius:18px; padding:3px 12px; font-size:11px; font-weight:800; white-space:nowrap; box-shadow:0 4px 14px rgba(0,0,0,0.8); display:flex; align-items:center; gap:6px;">
            <span style="width:${d.isBigDot ? '8px' : '6px'}; height:${d.isBigDot ? '8px' : '6px'}; border-radius:50%; background:${d.dot}; ${d.isPulse ? 'box-shadow:0 0 10px #ef4444;' : ''}" class="${d.isPulse ? 'pulse-marker' : ''}"></span>
            ${d.name}
          </div>`,
          className: '',
          iconSize: [85, 26],
          iconAnchor: [42, 13]
        });
        const dMarker = L.marker([d.lat, d.lng], { icon: dIcon });
        markersLayer.addLayer(dMarker);
      });

      // =========================================================================
      // C. MAP ICONS: TRUCK, DEPOT, WARNING TRIANGLE (IMAGE 1)
      // =========================================================================
      // 1. Blue Truck Icon
      const truckIcon = L.divIcon({
        html: `<div style="background:#2563eb; border:2px solid #ffffff; border-radius:6px; width:28px; height:28px; display:flex; align-items:center; justify-content:center; box-shadow:0 4px 12px rgba(0,0,0,0.7);">
          <svg style="width:16px; height:16px; color:#ffffff;" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M10 17h4V5H2v12h3"/><path d="M20 17h2v-3.34a4 4 0 0 0-1.17-2.83L19 9h-5v8h2"/><circle cx="7.5" cy="17.5" r="2.5"/><circle cx="17.5" cy="17.5" r="2.5"/></svg>
        </div>`,
        className: '',
        iconSize: [28, 28],
        iconAnchor: [14, 14]
      });
      markersLayer.addLayer(L.marker([10.7850, 106.6780], { icon: truckIcon }));

      // 2. Green Warehouse / Depot Icon
      const depotIcon = L.divIcon({
        html: `<div style="background:#10b981; border:2px solid #ffffff; border-radius:50%; width:28px; height:28px; display:flex; align-items:center; justify-content:center; box-shadow:0 4px 12px rgba(0,0,0,0.7);">
          <svg style="width:16px; height:16px; color:#ffffff;" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/></svg>
        </div>`,
        className: '',
        iconSize: [28, 28],
        iconAnchor: [14, 14]
      });
      markersLayer.addLayer(L.marker([10.7600, 106.6850], { icon: depotIcon }));

      // 3. Red Warning Alert Triangle Icon
      const alertIcon = L.divIcon({
        html: `<div style="background:#ef4444; border:2px solid #ffffff; border-radius:50%; width:28px; height:28px; display:flex; align-items:center; justify-content:center; box-shadow:0 0 14px rgba(239,68,68,0.9); animation:pulse 2s infinite;">
          <span style="color:#ffffff; font-size:13px; font-weight:bold; margin-top:-2px;">⚠️</span>
        </div>`,
        className: '',
        iconSize: [28, 28],
        iconAnchor: [14, 14]
      });
      markersLayer.addLayer(L.marker([10.7680, 106.6620], { icon: alertIcon }));

      // =========================================================================
      // D. DANGER CALLOUT BOX IN DISTRICT 7 (IMAGE 1)
      // =========================================================================
      const calloutIcon = L.divIcon({
        html: `<div style="background:rgba(10,18,40,0.96); border:1.5px solid rgba(239,68,68,0.7); border-radius:10px; padding:9px 14px; box-shadow:0 8px 25px rgba(0,0,0,0.85); color:#fff; min-width:175px;">
          <div style="color:#ef4444; font-weight:800; font-size:11px; display:flex; align-items:center; justify-content:space-between; gap:6px;">
            <span style="display:flex; align-items:center; gap:5px;">⚠️ Khu vực nguy cơ cao</span>
            <span style="font-size:10px; color:#94a3b8;">▾</span>
          </div>
          <div style="font-size:10.5px; color:#cbd5e1; margin-top:5px; display:flex; align-items:center; gap:6px;">
            <span style="width:6px; height:6px; border-radius:50%; background:#38bdf8; shrink-0;"></span>
            <span>Độ sâu dự báo: <strong style="color:#ffffff; font-family:monospace;">45 cm</strong></span>
          </div>
          <div style="font-size:10px; color:#94a3b8; margin-top:3px; display:flex; align-items:center; gap:6px;">
            <span style="width:6px; height:6px; border-radius:50%; background:#38bdf8; shrink-0;"></span>
            <span>Dự báo: <strong style="color:#ffffff; font-family:monospace;">16:00 – 17:00</strong></span>
          </div>
        </div>`,
        className: '',
        iconSize: [180, 70],
        iconAnchor: [-10, 35]
      });
      const calloutMarker = L.marker([10.7420, 106.7580], { icon: calloutIcon });
      markersLayer.addLayer(calloutMarker);

      // =========================================================================
      // E. WAREHOUSES & RE-ROUTE SAFE PATH
      // =========================================================================
      const warehouses = [
        { name: "Depot & Tổng Kho Tân Thuận (DC-01)", lat: 10.7600, lng: 106.7280, icon: '🏭', code: 'DC-01' },
        { name: "Kho Vệ Tinh Phú Mỹ Hưng (WH-02)", lat: 10.7280, lng: 106.7080, icon: '📦', code: 'WH-02' },
        { name: "Kho Hàng Lạnh Huỳnh Tấn Phát (WH-03)", lat: 10.7180, lng: 106.7450, icon: '❄️', code: 'WH-03' }
      ];

      warehouses.forEach(w => {
        const whIcon = L.divIcon({
          html: `<div style="background:#0f172a; border:2px solid #3b82f6; color:#93c5fd; border-radius:6px; padding:2px 6px; font-size:11px; font-weight:bold; white-space:nowrap; box-shadow:0 2px 8px rgba(0,0,0,0.7);">${w.icon} ${w.code}</div>`,
          className: '',
          iconSize: [60, 22],
          iconAnchor: [30, 11]
        });
        const whMarker = L.marker([w.lat, w.lng], { icon: whIcon });
        whMarker.bindPopup(`<strong class="text-xs text-white">${w.name}</strong><br><span class="text-[10px] text-emerald-400">1 Máy bơm (150m³/h) bảo vệ</span>`);
        markersLayer.addLayer(whMarker);
      });

      // Safe Route Polyline (Green glowing reroute path)
      const safeRoute = [
        [10.7600, 106.7280], // Depot Tân Thuận
        [10.7480, 106.7200], // Nguyễn Thị Thập
        [10.7380, 106.7150], // Nguyễn Văn Linh
        [10.7280, 106.7080]  // Phú Mỹ Hưng
      ];
      const poly = L.polyline(safeRoute, { color: '#10b981', weight: 5, dashArray: '6, 8', opacity: 0.95 });
      poly.bindPopup("<strong class='text-xs text-emerald-400'>Lộ Trình Né Ngập Xe VH_Q7_01 (DYNAMIC_REROUTE)</strong><br><span class='text-xs text-white'>Độ sâu max: 5.0cm (An toàn 100%)</span><br><span class='text-[10px] text-slate-400'>Tiết kiệm: 45,000,000 đ tránh thủy kích</span>");
      routesLayer.addLayer(poly);

      // 4. Fetch dynamic road network GeoJSON from backend
      try {
        const res = await fetch(`/api/v1/flood/realtime-map?horizon_min=${currentHorizon}&provider=synthetic`);
        const json = await res.json();
        if ((json.status === 'success' || json.status === 'SUCCESS') && json.data) {
          L.geoJSON(json.data, {
            filter: (f) => f.geometry.type === 'LineString',
            style: (f) => ({
              color: f.properties.color || '#64748b',
              weight: f.properties.line_weight || 3,
              opacity: 0.75
            }),
            onEachFeature: (f, layer) => {
              const p = f.properties;
              layer.bindPopup(`
                <div class="text-xs text-slate-200">
                  <strong class="text-white">${p.name || p.segment_id}</strong><br>
                  <span>Độ sâu dự báo: <b style="color:${p.color}">${p.predicted_depth_cm} cm</b></span><br>
                  <span class="text-[10px] text-slate-400">Cấp độ: ${p.severity_level} | Dự báo: +${p.horizon_min}m</span>
                </div>
              `);
            }
          }).addTo(routesLayer);
        }
      } catch (err) {
        console.warn("Could not load dynamic road network GeoJSON:", err);
      }
    }

    async function loadFleetAndOrders() {
      // 1. Fleet Table
      const fleetBody = document.getElementById('fleet-table-body');
      fleetBody.innerHTML = `
        <tr class="hover:bg-slate-800/40">
          <td class="py-2.5 font-bold text-white">VH_Q7_01</td>
          <td>Tải nhẹ (1.5 tấn)</td>
          <td><span class="px-2 py-0.5 rounded bg-blue-950 text-blue-400 border border-blue-800 font-semibold text-[10px]">DYNAMIC_REROUTE</span></td>
          <td>16:00</td>
          <td>3 đơn (Y tế, VIP)</td>
          <td class="text-emerald-400 font-bold">0 đ (An toàn)</td>
        </tr>
        <tr class="hover:bg-slate-800/40">
          <td class="py-2.5 font-bold text-white">VH_Q7_02</td>
          <td>Xe tải (2.5 tấn)</td>
          <td><span class="px-2 py-0.5 rounded bg-indigo-950 text-indigo-400 border border-indigo-800 font-semibold text-[10px]">PRE_DISPATCH</span></td>
          <td>15:30 (Sớm 30m)</td>
          <td>4 đơn bách hóa</td>
          <td class="text-emerald-400 font-bold">0 đ (An toàn)</td>
        </tr>
        <tr class="hover:bg-slate-800/40">
          <td class="py-2.5 font-bold text-white">VH_Q7_03</td>
          <td>Tải nhẹ (1.0 tấn)</td>
          <td><span class="px-2 py-0.5 rounded bg-amber-950 text-amber-400 border border-amber-800 font-semibold text-[10px]">HOLD_AND_WAIT</span></td>
          <td>17:30 (Chờ triều)</td>
          <td>2 đơn thường</td>
          <td class="text-emerald-400 font-bold">0 đ (Tránh triều)</td>
        </tr>
      `;

      // 2. Resources Table
      const resBody = document.getElementById('resources-table-body');
      resBody.innerHTML = `
        <tr class="hover:bg-slate-800/40">
          <td class="py-2.5 font-bold text-white">Tổng Kho Tân Thuận (DC-01)</td>
          <td>450,000,000 đ</td>
          <td><span class="text-blue-400 font-bold">1 Máy bơm (150 m³/h)</span></td>
          <td>2 Công nhân</td>
          <td class="text-emerald-400 font-bold">+45,000,000 đ</td>
        </tr>
        <tr class="hover:bg-slate-800/40">
          <td class="py-2.5 font-bold text-white">Kho Vệ Tinh Phú Mỹ Hưng (WH-02)</td>
          <td>320,000,000 đ</td>
          <td><span class="text-slate-400">0 (Cốt nền cao)</span></td>
          <td>1 Công nhân</td>
          <td class="text-emerald-400 font-bold">+18,000,000 đ</td>
        </tr>
        <tr class="hover:bg-slate-800/40">
          <td class="py-2.5 font-bold text-white">Kho Hàng Lạnh Huỳnh Tấn Phát (WH-03)</td>
          <td>680,000,000 đ</td>
          <td><span class="text-blue-400 font-bold">2 Máy bơm (300 m³/h)</span></td>
          <td>4 Công nhân</td>
          <td class="text-emerald-400 font-bold">+85,000,000 đ</td>
        </tr>
      `;

      // 3. Orders Table
      const ordersBody = document.getElementById('orders-table-body');
      ordersBody.innerHTML = `
        <tr class="hover:bg-slate-800/40">
          <td class="py-2 font-bold text-white">ORD_MED_HOSP_Q7</td>
          <td>Bệnh viện Quận 7 (CUST_MED_89)</td>
          <td class="text-blue-400 font-bold">120,000,000 đ</td>
          <td>15:00 - 16:30</td>
          <td class="text-rose-400">1,500,000 đ/h</td>
          <td><span class="text-emerald-400 font-bold">Ưu Tiên Giao</span></td>
        </tr>
        <tr class="hover:bg-slate-800/40">
          <td class="py-2 font-bold text-white">ORD_RETAIL_14</td>
          <td>Siêu Thị Lotte Mart (CUST_RET_14)</td>
          <td>85,000,000 đ</td>
          <td>16:00 - 18:00</td>
          <td class="text-slate-400">500,000 đ/h</td>
          <td><span class="text-cyan-400 font-bold">Pre-dispatch</span></td>
        </tr>
        <tr class="hover:bg-slate-800/40">
          <td class="py-2 font-bold text-white">ORD_GEN_28</td>
          <td>Kho Bách Hóa Tân Mỹ (CUST_GEN_28)</td>
          <td>45,000,000 đ</td>
          <td>17:00 - 19:30</td>
          <td class="text-slate-400">300,000 đ/h</td>
          <td><span class="text-amber-400 font-bold">Chờ Triều Rút</span></td>
        </tr>
      `;
    }

    async function loadAuditLogs() {
      try {
        const res = await fetch('/api/v1/audit/logs?page=1&page_size=5');
        const data = await res.json();
        const tbody = document.getElementById('audit-table-body');
        if ((data.status === 'success' || data.status === 'SUCCESS') && data.data?.items) {
          tbody.innerHTML = '';
          data.data.items.forEach(log => {
            const timeFormatted = log.timestamp.replace('T', ' ').substring(0, 19);
            tbody.innerHTML += `
              <tr class="hover:bg-slate-800/40">
                <td class="py-2 text-slate-400">${timeFormatted}</td>
                <td class="font-bold text-slate-200">${log.user_id}</td>
                <td><span class="px-2 py-0.5 rounded bg-slate-800 text-blue-400 font-semibold">${log.action_type}</span></td>
                <td class="text-emerald-400">${log.new_state_json ? log.new_state_json.substring(0, 35) + '...' : 'OK'}</td>
              </tr>
            `;
          });
        }
      } catch (err) {
        console.error("Lỗi khi tải audit logs:", err);
      }
    }

    // Semantic Directive Bar
    function setPrompt(text) {
      document.getElementById('prompt-input').value = text;
    }

    function clearPrompt() {
      document.getElementById('prompt-input').value = '';
      document.getElementById('ai-result-banner').classList.add('hidden');
    }

    async function executeSemanticPrompt(autoExecute) {
      const text = document.getElementById('prompt-input').value.trim();
      if (!text) {
        alert("Vui lòng nhập khẩu lệnh tiếng Việt trước khi biên dịch.");
        return;
      }

      const btn = autoExecute ? document.getElementById('btn-execute-prompt') : document.getElementById('btn-compile');
      btn.disabled = true;
      btn.innerHTML = `<span class="animate-spin">⏳</span> Đang xử lý...`;

      try {
        const endpoint = autoExecute ? '/api/v1/ai/execute-directive' : '/api/v1/ai/compile-directive';
        const res = await fetch(endpoint, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            user_command: text,
            scenario_id: currentScenarioId || "SCENARIO_Q7_PEAK_FLOOD",
            actor_role: "ROLE_DISPATCHER",
            auto_execute: autoExecute
          })
        });

        const data = await res.json();
        if ((data.status === 'success' || data.status === 'SUCCESS') && data.data) {
          const banner = document.getElementById('ai-result-banner');
          banner.classList.remove('hidden');
          document.getElementById('ai-res-intent').innerText = data.data.intent;
          document.getElementById('ai-res-provenance').innerText = data.provenance;
          document.getElementById('ai-res-explanation').innerText = data.data.explanation;

          if (autoExecute) {
            alert("Đã biên dịch và thực thi khẩu lệnh thành công qua cỗ máy tối ưu hóa!");
            loadDashboardData();
          }
        } else {
          alert("Lỗi biên dịch khẩu lệnh: " + (data.message || "Không xác định"));
        }
      } catch (err) {
        alert("Lỗi kết nối máy chủ AI: " + err);
      } finally {
        btn.disabled = false;
        btn.innerHTML = autoExecute ? `<i data-lucide="play" class="w-4 h-4"></i> Thực Thi Lệnh` : `<i data-lucide="cpu" class="w-4 h-4 text-blue-400"></i> Biên Dịch`;
        lucide.createIcons();
      }
    }

    // Tab Switching
    function switchTab(tabId) {
      document.querySelectorAll('.tab-content').forEach(el => el.classList.add('hidden'));
      document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.classList.remove('border-blue-500', 'text-blue-400');
        btn.classList.add('border-transparent', 'text-slate-400');
      });

      document.getElementById(tabId).classList.remove('hidden');
      const activeBtn = document.getElementById(`btn-${tabId}`);
      if (activeBtn) {
        activeBtn.classList.remove('border-transparent', 'text-slate-400');
        activeBtn.classList.add('border-blue-500', 'text-blue-400');
      }
    }

    // Time-Slider Horizon
    function setHorizon(hz) {
      currentHorizon = hz;
      document.querySelectorAll('.hz-btn').forEach(btn => {
        btn.classList.remove('bg-blue-600', 'text-white', 'font-bold');
        btn.classList.add('text-slate-400');
      });
      const activeBtn = document.querySelector(`.hz-btn[data-hz="${hz}"]`);
      if (activeBtn) {
        activeBtn.classList.add('bg-blue-600', 'text-white', 'font-bold');
        activeBtn.classList.remove('text-slate-400');
      }
      renderTacticalMapLocations();
    }

    // Human-in-the-Loop Approval Modal
    function openApprovalModal(action) {
      currentApprovalAction = action;
      const modal = document.getElementById('approval-modal');
      const title = document.getElementById('modal-approval-title');
      const desc = document.getElementById('modal-approval-desc');
      const confirmBtn = document.getElementById('btn-modal-confirm');

      if (action === 'APPROVE') {
        title.innerHTML = `<i data-lucide="check-circle" class="w-4 h-4 text-emerald-400"></i> Phê Duyệt Kế Hoạch Điều Phối`;
        desc.innerText = "Bạn đang phê duyệt phương án tối ưu hóa lộ trình xe né ngập và phân bổ máy bơm kho bãi. Kế hoạch sẽ được gắn dấu kiểm toán chính thức.";
        confirmBtn.className = "px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold rounded shadow transition";
        confirmBtn.innerText = "Xác Nhận Phê Duyệt";
      } else if (action === 'EXECUTE') {
        title.innerHTML = `<i data-lucide="send" class="w-4 h-4 text-blue-400"></i> Kích Hoạt Triển Khai Thực Địa`;
        desc.innerText = "Lệnh điều xe sẽ được phát trực tiếp tới ứng dụng tài xế và kế hoạch vận hành máy bơm sẽ được kích hoạt tại các kho bãi.";
        confirmBtn.className = "px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold rounded shadow transition";
        confirmBtn.innerText = "Phát Lệnh Triển Khai";
      } else if (action === 'REJECT') {
        title.innerHTML = `<i data-lucide="alert-triangle" class="w-4 h-4 text-rose-400"></i> Từ Chối Kế Hoạch`;
        desc.innerText = "Vui lòng nhập lý do từ chối để bộ phận điều phối hoặc solver điều chỉnh lại các ràng buộc vận hành.";
        confirmBtn.className = "px-4 py-2 bg-rose-600 hover:bg-rose-500 text-white text-xs font-bold rounded shadow transition";
        confirmBtn.innerText = "Xác Nhận Từ Chối";
      }

      modal.classList.remove('hidden');
      lucide.createIcons();
    }

    function closeApprovalModal() {
      document.getElementById('approval-modal').classList.add('hidden');
      document.getElementById('modal-notes').value = '';
    }

    async function confirmApprovalAction() {
      if (!currentRunId) {
        alert("Chưa có đợt tối ưu hóa nào đang hoạt động.");
        return;
      }
      const notes = document.getElementById('modal-notes').value.trim();
      let endpoint = '/api/v1/optimize/approve';
      if (currentApprovalAction === 'REJECT') endpoint = '/api/v1/optimize/reject';
      if (currentApprovalAction === 'EXECUTE') endpoint = '/api/v1/optimize/execute-plan';

      try {
        const res = await fetch(endpoint, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            run_id: currentRunId,
            action: currentApprovalAction,
            notes: notes || "Quyết định phê duyệt điều hành qua giao diện Dashboard."
          })
        });
        const data = await res.json();
        if (data.status === 'success' || data.status === 'SUCCESS') {
          alert(data.message || "Thao tác phê duyệt thành công!");
          closeApprovalModal();
          loadDashboardData();
        } else {
          alert("Lỗi: " + (data.message || "Không thể xử lý phê duyệt."));
        }
      } catch (err) {
        alert("Lỗi kết nối khi gửi phê duyệt: " + err);
      }
    }

    // Emergency Hold & Protect
    async function triggerEmergencyHoldAndProtect() {
      if (!confirm("CẢNH BÁO KHẨN CẤP: Bạn có chắc chắn muốn kích hoạt Giao thức Phòng vệ Khẩn cấp HOLD & PROTECT? Toàn bộ đội xe nhẹ sẽ bị khóa tại bến bãi và thông báo Force Majeure sẽ được phát.")) {
        return;
      }
      try {
        const res = await fetch('/api/v1/emergency/hold-and-protect', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            scenario_id: currentScenarioId || "SCENARIO_Q7_PEAK_FLOOD",
            reason: "Ngập sâu diện rộng trên 35cm vượt ngưỡng an toàn phương tiện tải nhẹ."
          })
        });
        const data = await res.json();
        if (data.status === 'success' || data.status === 'SUCCESS') {
          alert("ĐÃ KÍCH HOẠT GIAO THỨC PHÒNG VỆ KHẨN CẤP HOLD & PROTECT! Xe tải nhẹ đã khóa xuất bến 100%.");
          loadDashboardData();
        }
      } catch (err) {
        alert("Lỗi kích hoạt Hold & Protect: " + err);
      }
    }

    // Scenario Simulation
    function onScenarioSelectChange() {
      const sel = document.getElementById('scenario-select').value;
      if (sel === 'PRESET_Q7_HISTORIC_TIDE') {
        document.getElementById('sb-rain').innerText = '85.0 mm';
        document.getElementById('sb-tide').innerText = '1.68 m';
        document.getElementById('sb-budget').innerText = '10.0 tr';
      } else if (sel === 'PRESET_Q7_EXTREME_COMBO') {
        document.getElementById('sb-rain').innerText = '150.0 mm';
        document.getElementById('sb-tide').innerText = '1.80 m';
        document.getElementById('sb-budget').innerText = '25.0 tr';
      } else if (sel === 'PRESET_Q7_BUDGET_AUSTERITY') {
        document.getElementById('sb-rain').innerText = '60.0 mm';
        document.getElementById('sb-tide').innerText = '1.65 m';
        document.getElementById('sb-budget').innerText = '2.0 tr';
      }
    }

    async function runScenarioSimulation() {
      const btn = document.getElementById('btn-run-sim');
      btn.disabled = true;
      btn.innerHTML = `<span class="animate-spin">⏳</span> Đang giải thuật toán...`;

      try {
        const sel = document.getElementById('scenario-select').value;
        const resCreate = await fetch('/api/v1/scenarios', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name: `What-If: ${sel} (${new Date().toLocaleTimeString()})`,
            rainfall_accum_3h_mm: sel === 'PRESET_Q7_EXTREME_COMBO' ? 150.0 : (sel === 'PRESET_Q7_BUDGET_AUSTERITY' ? 60.0 : 85.0),
            peak_tide_level_m: sel === 'PRESET_Q7_EXTREME_COMBO' ? 1.80 : (sel === 'PRESET_Q7_BUDGET_AUSTERITY' ? 1.65 : 1.68),
            mitigation_budget_cap_vnd: sel === 'PRESET_Q7_EXTREME_COMBO' ? 25000000 : (sel === 'PRESET_Q7_BUDGET_AUSTERITY' ? 2000000 : 10000000)
          })
        });
        const scData = await resCreate.json();
        if ((scData.status === 'success' || scData.status === 'SUCCESS') && scData.data) {
          currentScenarioId = scData.data.id;
          const execRes = await fetch(`/api/v1/scenarios/${currentScenarioId}/execute?preferred_provider=synthetic`, {
            method: 'POST'
          });
          const execData = await execRes.json();
          if (execData.status === 'success' || execData.status === 'SUCCESS') {
            alert(`Mô phỏng What-If toàn trình thành công! Lợi ích ròng đạt ${execData.data.optimization_summary.net_economic_benefit_vnd.toLocaleString()} VNĐ.`);
            loadDashboardData();
          }
        }
      } catch (err) {
        alert("Lỗi khi chạy mô phỏng kịch bản: " + err);
      } finally {
        btn.disabled = false;
        btn.innerHTML = `<i data-lucide="play-circle" class="w-4 h-4"></i> Chạy Mô Phỏng Toàn Trình`;
        lucide.createIcons();
      }
    }

    // Scenario Comparison Matrix Modal
    async function openScenarioCompareModal() {
      document.getElementById('compare-modal').classList.remove('hidden');
      const container = document.getElementById('compare-matrix-content');
      container.innerHTML = `<div class="text-center py-6 text-slate-400">Đang chuẩn bị ma trận đối chuẩn đa kịch bản...</div>`;

      try {
        const resList = await fetch('/api/v1/scenarios?page=1&page_size=3');
        const listData = await resList.json();
        if ((listData.status === 'success' || listData.status === 'SUCCESS') && listData.data?.items && listData.data.items.length >= 2) {
          const ids = listData.data.items.slice(0, 3).map(s => s.id);
          const cmpRes = await fetch('/api/v1/scenarios/compare', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ scenario_ids: ids })
          });
          const cmpData = await cmpRes.json();
          if ((cmpData.status === 'success' || cmpData.status === 'SUCCESS') && cmpData.data) {
            renderCompareMatrix(cmpData.data);
            return;
          }
        }
        container.innerHTML = `<div class="text-amber-400 py-4 text-center">Chưa có đủ từ 2 kịch bản được tạo để so sánh. Vui lòng bấm 'Chạy Mô Phỏng Toàn Trình' thêm 1-2 lần.</div>`;
      } catch (err) {
        container.innerHTML = `<div class="text-rose-400 py-4 text-center">Lỗi khi tải ma trận so sánh: ${err}</div>`;
      }
    }

    function renderCompareMatrix(data) {
      const container = document.getElementById('compare-matrix-content');
      let tableHtml = `
        <table class="w-full text-left text-xs border border-slate-700">
          <thead>
            <tr class="bg-slate-800 text-slate-300 border-b border-slate-700">
              <th class="p-2.5">Chỉ Số Kinh Tế Vi Mô</th>
      `;
      data.compared_scenarios.forEach(s => {
        tableHtml += `<th class="p-2.5">${s.name}</th>`;
      });
      tableHtml += `</tr></thead><tbody class="divide-y divide-slate-800 text-slate-200 font-mono">`;

      const rows = [
        { label: 'Tổn Thất Cơ Sở (TEEL Base)', key: 'baseline_teel_vnd' },
        { label: 'Sau Tối Ưu (TEEL Opt)', key: 'optimized_teel_vnd' },
        { label: 'Thiệt Hại Tránh Được', key: 'gross_avoided_loss_vnd' },
        { label: 'Chi Phí Phòng Hộ', key: 'total_mitigation_cost_vnd' },
        { label: 'Lợi Ích Kinh Tế Ròng (NEB)', key: 'net_economic_benefit_vnd' },
        { label: 'Tỷ Lệ Tiết Kiệm (Gross)', key: 'gross_savings_rate_percent' },
        { label: 'Tỷ Lệ Tiết Kiệm Ròng (Net)', key: 'net_savings_rate_percent' },
        { label: 'Hệ Số Đòn Bẩy (ROI)', key: 'roi_multiplier' }
      ];

      rows.forEach(r => {
        tableHtml += `<tr><td class="p-2.5 font-bold font-sans text-slate-300">${r.label}</td>`;
        data.compared_scenarios.forEach(s => {
          const val = s.metrics[r.key];
          let formatted = val;
          if (typeof val === 'number') {
            formatted = val.toLocaleString() + (r.key.includes('percent') ? '%' : (r.key.includes('vnd') ? ' đ' : ''));
          }
          tableHtml += `<td class="p-2.5 text-emerald-400 font-bold">${formatted}</td>`;
        });
        tableHtml += `</tr>`;
      });

      tableHtml += `</tbody></table>`;
      container.innerHTML = tableHtml;
    }

    function closeScenarioCompareModal() {
      document.getElementById('compare-modal').classList.add('hidden');
    }

    function openExportModal() {
      const m = document.getElementById('export-modal');
      if (m) {
        m.classList.remove('hidden');
        m.classList.add('flex');
      }
      lucide.createIcons();
    }

    function closeExportModal() {
      const m = document.getElementById('export-modal');
      if (m) {
        m.classList.add('hidden');
        m.classList.remove('flex');
      }
    }

    // Close on Escape key
    document.addEventListener('keydown', function(e) {
      if (e.key === 'Escape') {
        closeExportModal();
        closeApprovalModal();
        closeScenarioCompareModal();
      }
    });

    function refreshDashboard() {
      const icon = document.getElementById('refresh-icon');
      if (icon) icon.classList.add('animate-spin');
      loadDashboardData().finally(() => {
        setTimeout(() => {
          if (icon) icon.classList.remove('animate-spin');
        }, 600);
      });
    }
  </script>
</body>
</html>
"""

def main():
    target_path = os.path.join(os.path.dirname(__file__), "..", "app", "templates", "dashboard.html")
    target_path = os.path.abspath(target_path)
    with open(target_path, "w", encoding="utf-8") as f:
        f.write(HTML_CONTENT)
    print("Successfully built Enterprise Dashboard at:", target_path)

if __name__ == "__main__":
    main()
