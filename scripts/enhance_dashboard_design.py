# -*- coding: utf-8 -*-
"""
Script to inject final UI/UX design refinements into build_enterprise_dashboard.py
and regenerate app/templates/dashboard.html to achieve 100% fidelity with Design Reference.
"""
import re
import sys

def main():
    with open("scripts/build_enterprise_dashboard.py", "r", encoding="utf-8") as f:
        content = f.read()

    # 1. Add SVG sparklines to the 4 KPI cards
    # Card 1 sparkline
    old_c1 = '<!-- Sparkline representation -->'
    new_c1 = '''<!-- Smooth SVG Sparkline Curve (Blue) -->
          <svg class="absolute right-3 bottom-12 w-24 h-10 text-cyan-400/25 pointer-events-none" viewBox="0 0 120 40" fill="none">
            <path d="M0 35 C 30 35, 45 10, 70 22 C 95 34, 105 12, 120 8" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>
            <path d="M0 35 C 30 35, 45 10, 70 22 C 95 34, 105 12, 120 8 L 120 40 L 0 40 Z" fill="currentColor" fill-opacity="0.1"/>
          </svg>
          <!-- Sparkline representation -->'''
    if old_c1 in content and new_c1 not in content:
        content = content.replace(old_c1, new_c1, 1)

    # Card 2 sparkline
    old_c2 = '<span>Thiệt hại tránh được:</span>'
    new_c2 = '''<!-- Smooth SVG Sparkline Curve (Emerald) -->
          <svg class="absolute right-3 bottom-12 w-24 h-10 text-emerald-400/25 pointer-events-none" viewBox="0 0 120 40" fill="none">
            <path d="M0 38 C 25 38, 45 15, 75 25 C 100 35, 110 10, 120 5" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>
            <path d="M0 38 C 25 38, 45 15, 75 25 C 100 35, 110 10, 120 5 L 120 40 L 0 40 Z" fill="currentColor" fill-opacity="0.1"/>
          </svg>
          <span>Thiệt hại tránh được:</span>'''
    if old_c2 in content and new_c2 not in content:
        content = content.replace(old_c2, new_c2, 1)

    # Card 3 sparkline
    old_c3 = '<span id="kpi-roi"'
    new_c3 = '''<!-- Smooth SVG Sparkline Curve (Indigo) -->
          <svg class="absolute right-3 bottom-12 w-24 h-10 text-indigo-400/25 pointer-events-none" viewBox="0 0 120 40" fill="none">
            <path d="M0 30 C 35 30, 50 12, 80 18 C 100 24, 110 8, 120 4" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>
            <path d="M0 30 C 35 30, 50 12, 80 18 C 100 24, 110 8, 120 4 L 120 40 L 0 40 Z" fill="currentColor" fill-opacity="0.1"/>
          </svg>
          <span id="kpi-roi"'''
    if old_c3 in content and new_c3 not in content:
        content = content.replace(old_c3, new_c3, 1)

    # Card 4 sparkline
    old_c4 = '<span id="kpi-approved-by">'
    new_c4 = '''<!-- Smooth SVG Sparkline Curve (Amber) -->
          <svg class="absolute right-3 bottom-12 w-24 h-10 text-amber-400/25 pointer-events-none" viewBox="0 0 120 40" fill="none">
            <path d="M0 32 C 30 32, 55 18, 85 24 C 105 30, 112 12, 120 6" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>
            <path d="M0 32 C 30 32, 55 18, 85 24 C 105 30, 112 12, 120 6 L 120 40 L 0 40 Z" fill="currentColor" fill-opacity="0.1"/>
          </svg>
          <span id="kpi-approved-by">'''
    if old_c4 in content and new_c4 not in content:
        content = content.replace(old_c4, new_c4, 1)

    # 2. Add Top Header Location Dropdown & Admin pill to match Image 5
    old_hdr = '<!-- Right Header Quick Controls -->'
    new_hdr = '''<!-- Location Selector & Admin Profile (From Reference Design) -->
      <div class="hidden xl:flex items-center space-x-3 text-xs">
        <div class="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800/80 border border-slate-700 text-slate-200 font-semibold cursor-pointer hover:bg-slate-700 transition">
          <i data-lucide="map-pin" class="w-3.5 h-3.5 text-blue-400"></i>
          <span>TP. Hồ Chí Minh</span>
          <i data-lucide="chevron-down" class="w-3 h-3 text-slate-400 ml-1"></i>
        </div>
      </div>

      <!-- Right Header Quick Controls -->'''
    if old_hdr in content and new_hdr not in content:
        content = content.replace(old_hdr, new_hdr, 1)

    # 3. Add Re-center button and Overlay Legend on the Map container
    old_map = '<!-- Leaflet Map Container -->\\n          <div id="tactical-map" class="tactical-map relative"></div>'
    # Try exact match or with regex
    map_target = '<div id="tactical-map" class="tactical-map relative"></div>'
    map_replacement = '''<div class="relative w-full">
            <div id="tactical-map" class="tactical-map relative"></div>

            <!-- Locate / Re-center Floating Action Button -->
            <button onclick="recenterMap()" title="Định vị / Trở về Quận 7 trọng điểm" class="absolute top-20 left-3 z-[400] w-8 h-8 rounded-lg bg-[#0f172a]/90 hover:bg-slate-800 border border-slate-700 text-slate-300 hover:text-white flex items-center justify-center shadow-lg transition">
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
          </div>'''
    if map_target in content:
        content = content.replace(map_target, map_replacement, 1)

    # 4. Add SVG Circular Radial Gauge in Panel 4C
    old_gauge = '<!-- System Status Radial / Resources -->'
    new_gauge = '''<!-- System Status Radial / Resources -->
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
          </div>'''
    if old_gauge in content and new_gauge not in content:
        content = content.replace(old_gauge, new_gauge, 1)

    # 5. In JS: Add District markers, Warning callout box, and recenterMap function
    district_code = '''      // 0. District label badges across HCMC (from Reference Design)
      const districts = [
        { name: "Quận 12", lat: 10.8672, lng: 106.6413 },
        { name: "Thủ Đức", lat: 10.8494, lng: 106.7537 },
        { name: "Tân Bình", lat: 10.8014, lng: 106.6528 },
        { name: "Bình Thạnh", lat: 10.8033, lng: 106.7111 },
        { name: "Quận 1", lat: 10.7756, lng: 106.7004 },
        { name: "Quận 7", lat: 10.7340, lng: 106.7219, isHighlight: true }
      ];
      districts.forEach(d => {
        const dIcon = L.divIcon({
          html: `<div style="background:rgba(10,18,40,0.88); border:${d.isHighlight ? '2px solid #ef4444' : '1px solid #38bdf8'}; color:#ffffff; border-radius:14px; padding:2px 8px; font-size:11px; font-weight:800; white-space:nowrap; box-shadow:0 3px 10px rgba(0,0,0,0.7); display:flex; align-items:center; gap:4px;">
            ${d.isHighlight ? '<span style=\\"width:6px; height:6px; border-radius:50%; background:#ef4444;\\" class=\\"pulse-marker\\"></span>' : ''}
            ${d.name}
          </div>`,
          className: '',
          iconSize: [75, 24],
          iconAnchor: [37, 12]
        });
        const dMarker = L.marker([d.lat, d.lng], { icon: dIcon });
        markersLayer.addLayer(dMarker);
      });

      // District 7 Priority Danger Callout Badge
      const calloutIcon = L.divIcon({
        html: `<div style="background:#0a1228; border:1px solid #ef4444; border-radius:8px; padding:6px 10px; font-size:11px; box-shadow:0 4px 14px rgba(0,0,0,0.85); color:#fff; min-width:145px;">
          <div style="color:#f87171; font-weight:bold; display:flex; align-items:center; gap:4px;">
            <span style=\\"width:6px; height:6px; border-radius:50%; background:#ef4444;\\"></span> Khu vực nguy cơ cao
          </div>
          <div style="font-size:10px; color:#cbd5e1; margin-top:2px;">Độ sâu dự báo: <strong style="color:#f87171; font-family:monospace;">45 cm</strong></div>
          <div style="font-size:9px; color:#94a3b8;">Dự báo: 16:00 — 17:00</div>
        </div>`,
        className: '',
        iconSize: [155, 60],
        iconAnchor: [-10, 30]
      });
      const calloutMarker = L.marker([10.7300, 106.7260], { icon: calloutIcon });
      markersLayer.addLayer(calloutMarker);
'''
    old_wh = '// 1. Warehouse & Depot custom markers'
    if old_wh in content and 'District label badges' not in content:
        content = content.replace(old_wh, district_code + '\n      ' + old_wh, 1)

    # Add recenterMap function
    recenter_code = '''    let isZoomedOverview = false;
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
'''
    if 'function recenterMap()' not in content:
        old_init_map = 'function initMap() {'
        content = content.replace(old_init_map, recenter_code + '\n    ' + old_init_map, 1)

    with open("scripts/build_enterprise_dashboard.py", "w", encoding="utf-8") as f:
        f.write(content)
    print("Enhanced scripts/build_enterprise_dashboard.py successfully.")

if __name__ == "__main__":
    main()
