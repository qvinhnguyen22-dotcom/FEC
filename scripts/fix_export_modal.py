# -*- coding: utf-8 -*-
"""
Fix export-modal z-index and enhance interaction in dashboard.html and build_enterprise_dashboard.py.
"""
import sys

def fix_file(file_path):
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    # 1. Replace modal container z-50 with z-[9999]
    old_modal_start = '<div id="export-modal" class="hidden fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">'
    new_modal_start = '<div id="export-modal" onclick="if(event.target === this) closeExportModal()" class="hidden fixed inset-0 z-[9999] bg-black/85 backdrop-blur-md flex items-center justify-center p-4">'

    if old_modal_start in content:
        content = content.replace(old_modal_start, new_modal_start, 1)

    # 2. Enhance the export modal content
    old_modal_inner = '''  <!-- Modal 3: Export Reports Modal -->
  <div id="export-modal" onclick="if(event.target === this) closeExportModal()" class="hidden fixed inset-0 z-[9999] bg-black/85 backdrop-blur-md flex items-center justify-center p-4">
    <div class="bg-[#0f172a] border border-slate-700 rounded-xl max-w-md w-full p-6 shadow-2xl space-y-4">
      <div class="flex items-center justify-between border-b border-slate-800 pb-3">
        <h3 class="text-sm font-bold text-white flex items-center gap-2">
          <i data-lucide="download" class="w-4 h-4 text-indigo-400"></i> Xuất Báo Cáo Nghiệp Vụ
        </h3>
        <button onclick="closeExportModal()" class="text-slate-400 hover:text-white">✕</button>
      </div>'''

    new_modal_block = '''  <!-- Modal 3: Export Reports Modal -->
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
  </div>'''

    # Replace the whole export modal block if found
    idx_start = content.find('<!-- Modal 3: Export Reports Modal -->')
    if idx_start != -1:
        idx_end = content.find('<!-- ========================================================================= -->\n  <!-- JAVASCRIPT BUSINESS & INTERACTION LOGIC', idx_start)
        if idx_end != -1:
            content = content[:idx_start] + new_modal_block + '\n\n  ' + content[idx_end:]

    # Enhance JS openExportModal & closeExportModal
    old_js = '''function openExportModal() {
      document.getElementById('export-modal').classList.remove('hidden');
      lucide.createIcons();
    }

    function closeExportModal() {
      document.getElementById('export-modal').classList.add('hidden');
    }'''

    new_js = '''function openExportModal() {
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
    });'''

    if old_js in content:
        content = content.replace(old_js, new_js, 1)

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Fixed {file_path} successfully.")

if __name__ == "__main__":
    fix_file("app/templates/dashboard.html")
    fix_file("scripts/build_enterprise_dashboard.py")
