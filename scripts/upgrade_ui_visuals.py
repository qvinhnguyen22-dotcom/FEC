# -*- coding: utf-8 -*-
"""
Upgrade Dashboard UI to 100% match user's uploaded reference images:
- Image 1: Satellite aerial map with multi-tiered flood plumes, district pills, callout card, truck/depot/warning icons, floating legend.
- Image 2: Electric blue neon FEC brand crest, deep royal blue sidebar items, night cityscape photo of TP. Hồ Chí Minh with Landmark 81 on the Saigon River.
"""
import sys

def upgrade_dashboard():
    with open("scripts/build_enterprise_dashboard.py", "r", encoding="utf-8") as f:
        code = f.read()

    # =========================================================================
    # 1. SIDEBAR UPGRADE (IMAGE 2)
    # =========================================================================

    # Replace Sidebar Brand Logo
    old_logo_pattern = '''    <!-- Brand Logo Crest -->
    <div class="p-4 border-b border-slate-800/80 flex items-center gap-3">
      <div class="w-10 h-10 rounded-xl bg-gradient-to-br from-blue-600 via-indigo-600 to-cyan-500 flex items-center justify-center font-black text-white shadow-lg shadow-blue-500/25 border border-blue-400/30">
        <i data-lucide="waves" class="w-5 h-5 text-white"></i>
      </div>
      <div>
        <div class="text-sm font-extrabold text-white tracking-wider flex items-center gap-1.5">
          FEC <span class="text-blue-400 text-xs font-mono font-bold">2.1</span>
        </div>
        <div class="text-[10px] text-slate-400 font-medium leading-tight">FLOOD ECONOMIC COMMANDER</div>
      </div>
    </div>'''

    new_logo = '''    <!-- Brand Logo Crest (From Image 2 Reference) -->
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
    </div>'''

    if old_logo_pattern in code:
        code = code.replace(old_logo_pattern, new_logo, 1)

    # Replace Sidebar Menu Items with Image 2 exact styling
    old_nav_pattern = '''    <!-- Navigation Menu Items -->
    <nav class="flex-1 px-3 py-4 space-y-1 text-xs overflow-y-auto">
      <div class="text-[10px] font-bold text-slate-400 uppercase tracking-wider px-3 mb-2">Phân Hệ Tác Chiến</div>

      <!-- Item 1: Bảng Chỉ Huy (Active) -->
      <a href="/dashboard" class="sidebar-active flex items-center gap-3 px-3 py-2.5 rounded-lg text-white font-semibold transition group">
        <i data-lucide="layout-dashboard" class="w-4 h-4 text-blue-400"></i>
        <span>Bảng Chỉ Huy</span>
      </a>'''

    new_nav = '''    <!-- Navigation Menu Items (Styled matching Image 2) -->
    <nav class="flex-1 px-3 py-3 space-y-1.5 text-xs overflow-y-auto">
      <!-- Item 1: Tổng quan / Bảng Chỉ Huy (Active - Gradient Blue Pill with Glow) -->
      <a href="/dashboard" class="flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-white font-bold transition shadow-lg shadow-blue-600/35 border border-blue-400/40" style="background: linear-gradient(90deg, #1d4ed8 0%, #2563eb 100%);">
        <i data-lucide="home" class="w-4 h-4 text-white"></i>
        <span>Tổng quan (Bảng Chỉ Huy)</span>
      </a>'''

    if old_nav_pattern in code:
        code = code.replace(old_nav_pattern, new_nav, 1)

    # Replace Sidebar Bottom with HCMC Skyline Photo Card (Image 2)
    old_skyline_pattern = '''    <!-- Sidebar Bottom Skyline Badge -->
    <div class="p-3 m-3 bg-[#0c1630] border border-slate-800 rounded-xl text-center space-y-1 shadow-inner">
      <div class="text-[11px] font-bold text-blue-300 flex items-center justify-center gap-1.5">
        <i data-lucide="building-2" class="w-3.5 h-3.5 text-blue-400"></i>
        TP. Hồ Chí Minh
      </div>
      <div class="text-[9px] text-slate-400 leading-tight">Thành phố thông minh<br>Chủ động ứng phó — Phát triển bền vững</div>
      <div class="text-[9px] text-blue-400 font-mono pt-1 border-t border-slate-800/80">FEC 2.1.0 | HCMUTE 2026</div>
    </div>'''

    new_skyline = '''    <!-- Sidebar Bottom Skyline Photo (From Image 2 Reference) -->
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
    </div>'''

    if old_skyline_pattern in code:
        code = code.replace(old_skyline_pattern, new_skyline, 1)

    # =========================================================================
    # 2. MAP UPGRADE (IMAGE 1)
    # =========================================================================

    # In initMap(), switch to Esri World Imagery (Satellite) + Boundaries & Places
    old_map_init = '''function initMap() {
      map = L.map('tactical-map').setView(Q7_CENTER, 13);
      L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}', {
        attribution: '&copy; Esri & OpenStreetMap contributors',
        maxZoom: 18
      }).addTo(map);'''

    new_map_init = '''function initMap() {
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
      L.control.zoom({ position: 'topleft' }).addTo(map);'''

    if old_map_init in code:
        code = code.replace(old_map_init, new_map_init, 1)

    # Re-center button on Map (White box with locate crosshair icon)
    old_recenter_btn = '<button onclick="recenterMap()" title="Định vị / Trở về Quận 7 trọng điểm" class="absolute top-20 left-3 z-[400] w-8 h-8 rounded-lg bg-[#0f172a]/90 hover:bg-slate-800 border border-slate-700 text-slate-300 hover:text-white flex items-center justify-center shadow-lg transition">'
    new_recenter_btn = '<button onclick="recenterMap()" title="Định vị / Chuyển chế độ Quận 7 & Toàn TP" class="absolute top-[80px] left-[10px] z-[1000] w-[34px] h-[34px] rounded-md bg-white hover:bg-slate-100 border-2 border-slate-300 text-slate-800 flex items-center justify-center shadow-md transition">'

    if old_recenter_btn in code:
        code = code.replace(old_recenter_btn, new_recenter_btn, 1)

    # In renderTacticalMapLocations, add the multi-tiered flood plumes and icons from Image 1
    old_render_locations = 'async function renderTacticalMapLocations() {'
    
    # Let's inspect where renderTacticalMapLocations is and replace it with the rich Image 1 implementation
    idx_render = code.find('async function renderTacticalMapLocations()')
    if idx_render != -1:
        idx_render_end = code.find('// 4. Fetch dynamic road network GeoJSON from backend', idx_render)
        if idx_render_end != -1:
            new_render_body = '''async function renderTacticalMapLocations() {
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

      '''
            code = code[:idx_render] + new_render_body + code[idx_render_end:]

    with open("scripts/build_enterprise_dashboard.py", "w", encoding="utf-8") as f:
        f.write(code)

    print("Updated scripts/build_enterprise_dashboard.py successfully.")

if __name__ == "__main__":
    upgrade_dashboard()
