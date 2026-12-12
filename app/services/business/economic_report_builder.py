# -*- coding: utf-8 -*-
"""
Two-Level Economic Audit Report Builder (FEC 3.0):
1. Firm-Level Microeconomic Report (/enterprise): Strictly isolated to 1 Enterprise Tenant's facilities,
   fleet, TEEL/NEB, SHA-256 Insurance Rebate, and Command-dispatched routes.
2. Macro-Consolidated Command Report (/dashboard): Aggregates ALL Enterprise Tenants across the ecosystem
   plus Platform Rescue GMV, Counter-Cyclical Commissions, SaaS MRR, and CSR Humanitarian Fund.
"""

from datetime import datetime, timezone
import html
from typing import Any, Dict, List
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.schema import EnterpriseTenant
from app.services.business.enterprise_portal_service import EnterprisePortalService
from app.services.business.rescue_pricing_engine import RescuePricingEngine


def _esc(val: Any) -> str:
    """Strictly HTML-escape all dynamic text to prevent Stored XSS in audit reports."""
    return html.escape(str(val if val is not None else ""), quote=True)


def _fmt_vnd(val: Any) -> str:
    return f"{int(round(float(val or 0))):,}".replace(",", ".") + " VNĐ"


class EconomicReportBuilder:
    """Generates print-ready HTML/PDF and Excel-ready UTF-8-BOM CSV reports at both Micro and Macro levels."""

    def __init__(self, db: Session):
        self.db = db
        self.portal = EnterprisePortalService(db)
        self.pricing = RescuePricingEngine(db)

    # ==========================================================================
    # LEVEL 1: FIRM-LEVEL MICROECONOMIC REPORT (SINGLE ENTERPRISE ONLY)
    # ==========================================================================
    def export_enterprise_html(self, tenant_id: str) -> str:
        ws = self.portal.get_tenant_workspace(tenant_id)
        t = ws["tenant"]
        spec = ws["tier_spec"]
        ins = ws["insurance_certificate"]
        opt = ws["optimization"]
        eco = opt["economics"]
        rt = opt["routing"]
        rs = opt["resources"]
        now_str = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")

        fac_rows = "".join(
            f"""<tr>
              <td><strong>{_esc(f['name'])}</strong></td>
              <td>{_esc(f['facility_type'])}</td>
              <td class="num">{_fmt_vnd(f['inventory_value_vnd'])}</td>
              <td class="num">{_fmt_vnd(f['hourly_downtime_loss_vnd'])}/h</td>
              <td class="num">{_esc(f['mobile_pumps_capacity'])} bơm</td>
              <td class="num">{_esc(f['predicted_water_depth_cm'])} cm</td>
            </tr>"""
            for f in ws["facilities"]
        )

        route_rows = "".join(
            f"""<tr>
              <td class="mono">{_esc((r.get('plate_no_hash') or '')[:10].upper())}</td>
              <td>{_esc(r.get('vehicle_type'))} ({_esc(r.get('max_wading_depth_cm'))}cm)</td>
              <td><strong>{_esc(r.get('strategy'))}</strong></td>
              <td class="mono">{_esc(r.get('planned_departure_clock'))}</td>
              <td class="num">{len(r.get('orders_serviced') or [])} đơn</td>
              <td class="num">{_esc(r.get('total_distance_km'))} km</td>
              <td class="num">{_fmt_vnd(r.get('detour_fuel_cost_vnd'))}</td>
            </tr>"""
            for r in (rt.get("routes") or [])
        )

        pump_rows = "".join(
            f"""<tr>
              <td><strong>{_esc(a.get('facility_name'))}</strong></td>
              <td class="num">{_esc(a.get('water_depth_cm'))} cm → {_esc(a.get('residual_water_depth_cm'))} cm</td>
              <td class="num">{_esc(a.get('pumps_allocated'))} bơm • {_esc(a.get('workers_allocated'))} người</td>
              <td class="num">{_fmt_vnd(a.get('total_mitigation_cost_vnd'))}</td>
              <td class="num pos">+{_fmt_vnd(a.get('avoided_inventory_loss_vnd'))}</td>
              <td class="num">{_esc(a.get('benefit_cost_ratio'))}x</td>
            </tr>"""
            for a in (rs.get("allocations") or [])
        ) or '<tr><td colspan="6" style="text-align:center;color:#64748b">Không yêu cầu bơm khẩn cấp hoặc đang ở gói cơ bản.</td></tr>'

        safe_company = _esc(t['company_name'])
        safe_tenant_id = _esc(t['id'])
        safe_tenant_code = _esc(t['tenant_code'])
        safe_tax_code = _esc(t['tax_code'])
        safe_tier_label = _esc(spec['short_label'])
        safe_roi = _esc(eco['roi_multiplier'])

        return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <title>Báo Cáo Kinh Tế Vi Mô — {safe_company}</title>
  <style>
    body {{ font-family: 'Segoe UI', Inter, Arial, sans-serif; color: #0f172a; background: #f8fafc; margin: 0; padding: 28px; }}
    .sheet {{ max-width: 1020px; margin: 0 auto; background: #ffffff; border: 1px solid #cbd5e1; border-radius: 14px; padding: 32px; box-shadow: 0 8px 24px rgba(15,23,42,0.06); }}
    .hdr {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 3px solid #059669; padding-bottom: 18px; margin-bottom: 22px; }}
    .tag {{ display: inline-block; background: #ecfdf5; color: #047857; border: 1px solid #6ee7b7; font-size: 11px; font-weight: 800; padding: 3px 10px; border-radius: 999px; }}
    h1 {{ font-size: 21px; margin: 8px 0 4px; color: #064e3b; }}
    h2 {{ font-size: 14px; text-transform: uppercase; color: #065f46; border-left: 4px solid #059669; padding-left: 10px; margin: 24px 0 10px; }}
    .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 16px 0; }}
    .kpi {{ background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 10px; padding: 12px 14px; }}
    .kpi .lbl {{ font-size: 11px; color: #475569; font-weight: 600; }}
    .kpi .val {{ font-size: 17px; font-weight: 900; color: #065f46; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; margin-top: 8px; }}
    th, td {{ border: 1px solid #e2e8f0; padding: 8px 10px; text-align: left; }}
    th {{ background: #f1f5f9; color: #334155; font-weight: 700; font-size: 11.5px; }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    .mono {{ font-family: Consolas, monospace; }}
    .pos {{ color: #047857; font-weight: 800; }}
    .neg {{ color: #be123c; font-weight: 700; }}
    .print-bar {{ display: flex; justify-content: flex-end; gap: 10px; margin-bottom: 14px; }}
    .btn {{ background: #059669; color: #fff; border: none; padding: 8px 16px; border-radius: 8px; font-weight: 700; cursor: pointer; text-decoration: none; font-size: 12.5px; }}
    @media print {{ .print-bar {{ display: none; }} body {{ background: #fff; padding: 0; }} .sheet {{ box-shadow: none; border: none; }} }}
  </style>
</head>
<body>
  <div class="sheet">
    <div class="print-bar">
      <a class="btn" style="background:#0284c7" href="/api/v1/enterprise/tenants/{safe_tenant_id}/report?format=csv" onclick="const t=new URLSearchParams(location.search).get('token');if(t&amp;&amp;!this.href.includes('token=')){{this.href+=(this.href.includes('?')?'&amp;':'?')+'token='+encodeURIComponent(t);}}">⬇ Tải Tệp CSV Đơn Vị</a>
      <button class="btn" onclick="window.print()">🖨️ In / Lưu PDF Kiểm Toán</button>
    </div>
    <div class="hdr">
      <div>
        <span class="tag">BÁO CÁO KINH TẾ VI MÔ ĐỘC LẬP • CHỈ RIÊNG DỮ LIỆU ĐƠN VỊ</span>
        <h1>{safe_company}</h1>
        <div style="font-size:12.5px;color:#475569">Mã định danh: <strong>{safe_tenant_code}</strong> • MST: <strong>{safe_tax_code}</strong> • Gói: <strong>{safe_tier_label}</strong></div>
      </div>
      <div style="text-align:right;font-size:12px;color:#475569">
        <div><strong>FLOOD ECONOMIC COMMANDER 3.0</strong></div>
        <div>Lệnh đồng bộ Trung tâm: Mưa {opt['rainfall_mm']:.0f}mm • Triều +{opt['tide_level_m']:.2f}m</div>
        <div>Xuất lúc: {now_str}</div>
      </div>
    </div>

    <div class="kpis">
      <div class="kpi">
        <div class="lbl">Tổn thất Thụ động (Baseline TEEL)</div>
        <div class="val neg">{_fmt_vnd(eco['baseline_teel_vnd'])}</div>
      </div>
      <div class="kpi">
        <div class="lbl">Tổn thất Sau Điều phối FEC</div>
        <div class="val">{_fmt_vnd(eco['optimized_teel_vnd'])}</div>
      </div>
      <div class="kpi">
        <div class="lbl">Lợi Ích Kinh Tế Ròng (NEB)</div>
        <div class="val pos">+{_fmt_vnd(eco['net_economic_benefit_vnd'])}</div>
      </div>
      <div class="kpi">
        <div class="lbl">Khấu Trừ Phí Bảo Hiểm Năm ({ins['rebate_percent']}%)</div>
        <div class="val pos">-{_fmt_vnd(ins['estimated_annual_rebate_vnd'])}</div>
      </div>
    </div>

    <h2>1. Hạch Toán Kinh Tế Vi Mô &amp; Hiệu Quả Gói Thuê Bao ({safe_tier_label})</h2>
    <table>
      <tr><th>Chỉ tiêu Tài chính Kiểm toán</th><th class="num">Giá trị (VNĐ)</th><th>Ghi chú Hạch toán</th></tr>
      <tr><td>Rủi ro thủy kích đội xe (nếu không điều phối né ngập)</td><td class="num neg">{_fmt_vnd(eco['baseline_stall_cost_vnd'])}</td><td>Định mức đại tu 35.000.000đ/xe</td></tr>
      <tr><td>Phạt trễ hạn hợp đồng SLA (thụ động)</td><td class="num neg">{_fmt_vnd(eco['baseline_sla_cost_vnd'])}</td><td>Theo cam kết giao hàng của đơn vị</td></tr>
      <tr><td>Rủi ro hư hại tồn kho &amp; dừng chuyền nhà máy (thụ động)</td><td class="num neg">{_fmt_vnd(eco['baseline_inventory_loss_vnd'])}</td><td>Đường cong hư hại Depth-Damage</td></tr>
      <tr><td><strong>Tổng Thiệt Hại Tránh Được (Gross Avoided Loss)</strong></td><td class="num pos"><strong>+{_fmt_vnd(eco['gross_avoided_loss_vnd'])}</strong></td><td>Tỷ lệ giảm thiểu: {_esc(eco['gross_savings_rate_pct'])}%</td></tr>
      <tr><td>Chi phí can thiệp bơm &amp; nhân lực phòng hộ</td><td class="num">{_fmt_vnd(eco['mitigation_cost_vnd'])}</td><td>Tối ưu bằng SCIP MILP</td></tr>
      <tr><td><strong>Lợi Ích Kinh Tế Ròng (Net Economic Benefit - NEB)</strong></td><td class="num pos"><strong>+{_fmt_vnd(eco['net_economic_benefit_vnd'])}</strong></td><td>Hệ số hoàn vốn ROI: <strong>{safe_roi}</strong></td></tr>
      <tr><td>Doanh thu cho thuê chéo máy bơm Mutual-Aid lũy kế</td><td class="num pos">+{_fmt_vnd(t['mutual_aid_earned_vnd'])}</td><td>Hưởng 88%–92% phí ca ứng cứu</td></tr>
    </table>

    <h2>2. Danh Mục Kho Xưởng &amp; Nhà Máy Thuộc Quản Lý Của Đơn Vị</h2>
    <table>
      <thead><tr><th>Tên Cơ Sở</th><th>Loại Hình</th><th class="num">Giá Trị Tồn Kho</th><th class="num">Lỗ Dừng Chuyền/Giờ</th><th class="num">Máy Bơm</th><th class="num">Ngập Dự Báo</th></tr></thead>
      <tbody>{fac_rows}</tbody>
    </table>

    <h2>3. Kế Hoạch Phân Bổ Máy Bơm Bảo Vệ Kho / Nhà Máy (Từ Trung Tâm Chỉ Huy)</h2>
    <table>
      <thead><tr><th>Cơ Sở</th><th class="num">Độ Sâu Trước → Sau Bơm</th><th class="num">Nguồn Lực Cấp</th><th class="num">Chi Phí</th><th class="num">Tài Sản Bảo Vệ</th><th class="num">BCR</th></tr></thead>
      <tbody>{pump_rows}</tbody>
    </table>

    <h2>4. Lệnh Điều Phối Lộ Trình Đội Xe Của Đơn Vị ({rt.get('total_vehicles_assigned')} Xe • {rt.get('total_orders_serviced')} Đơn)</h2>
    <table>
      <thead><tr><th>Mã Xe (SHA-256)</th><th>Loại Xe</th><th>Chiến Lược</th><th>Xuất Bến</th><th class="num">Số Đơn</th><th class="num">Quãng Đường</th><th class="num">Chi Phí Dầu</th></tr></thead>
      <tbody>{route_rows}</tbody>
    </table>
  </div>
</body>
</html>"""

    def export_enterprise_csv(self, tenant_id: str) -> str:
        ws = self.portal.get_tenant_workspace(tenant_id)
        t = ws["tenant"]
        spec = ws.get("tier_spec") or {}
        eco = ws["optimization"]["economics"]
        ins = ws["insurance_certificate"]
        tier_label = spec.get("short_label") or t["subscription_tier"]
        lines = [
            "\ufeffHạng mục,Mã đơn vị,Chỉ tiêu kinh tế,Giá trị (VNĐ),Ghi chú",
            f"Thông tin đơn vị,{t['tenant_code']},Gói thuê bao SaaS,{t['monthly_fee_vnd']},{tier_label}",
            f"Kinh tế vi mô,{t['tenant_code']},Thiệt hại cơ sở khi chưa tối ưu (TEEL cơ sở),{eco['baseline_teel_vnd']},Thiệt hại thụ động nếu không điều phối",
            f"Kinh tế vi mô,{t['tenant_code']},Thiệt hại sau điều phối tối ưu (TEEL tối ưu),{eco['optimized_teel_vnd']},Sau điều phối LightGBM + OR-Tools + MILP",
            f"Kinh tế vi mô,{t['tenant_code']},Tổng thiệt hại tránh được,{eco['gross_avoided_loss_vnd']},Giá trị tài sản và đơn hàng được bảo vệ",
            f"Kinh tế vi mô,{t['tenant_code']},Chi phí máy bơm và nhân lực,{eco['mitigation_cost_vnd']},Chi phí vận hành ứng phó ca ngập",
            f"Kinh tế vi mô,{t['tenant_code']},Lợi ích kinh tế ròng (NEB),{eco['net_economic_benefit_vnd']},Hiệu suất hoàn vốn ROI {eco['roi_multiplier']}",
            f"Bảo hiểm SHA-256,{t['tenant_code']},Khấu trừ phí bảo hiểm hàng năm,{ins['estimated_annual_rebate_vnd']},Giảm {ins['rebate_percent']}% phí bảo hiểm kho xưởng/thủy kích",
            f"Chia sẻ Mutual-Aid,{t['tenant_code']},Doanh thu cho thuê chéo máy bơm,{t['mutual_aid_earned_vnd']},Doanh thu chia sẻ nguồn lực B2B",
        ]
        return "\n".join(lines)

    # ==========================================================================
    # LEVEL 2: MACRO-CONSOLIDATED ALL-ENTERPRISES & PLATFORM REPORT (/dashboard)
    # ==========================================================================
    def export_consolidated_command_html(self) -> str:
        self.portal.ensure_ecosystem_seeded()
        hub = self.portal.list_tenants_and_datacenter_summary()
        rev = self.pricing.get_platform_revenue_ledger()
        rk = rev["kpis"]
        now_str = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")

        tenants = list(self.db.scalars(select(EnterpriseTenant).order_by(EnterpriseTenant.created_at.asc())).all())
        ent_rows_html: List[str] = []
        sum_inv = 0
        sum_base = 0
        sum_opt = 0
        sum_avoided = 0
        sum_mit = 0
        sum_neb = 0
        sum_fac = 0
        sum_veh = 0

        for t in tenants:
            ws = self.portal.get_tenant_workspace(t.id)
            eco = ws["optimization"]["economics"]
            inv_v = sum(int(f["inventory_value_vnd"] or 0) for f in ws["facilities"])
            fcnt = len(ws["facilities"])
            vcnt = len(ws["vehicles"])

            sum_inv += inv_v
            sum_base += int(eco["baseline_teel_vnd"])
            sum_opt += int(eco["optimized_teel_vnd"])
            sum_avoided += int(eco["gross_avoided_loss_vnd"])
            sum_mit += int(eco["mitigation_cost_vnd"])
            sum_neb += int(eco["net_economic_benefit_vnd"])
            sum_fac += fcnt
            sum_veh += vcnt

            ent_rows_html.append(
                f"""<tr>
                  <td><strong>{_esc(t.company_name)}</strong><br/><span style="font-size:10.5px;color:#64748b">{_esc(t.tenant_code)} • {_esc(t.business_type)}</span></td>
                  <td><strong>{_esc(ws['tier_spec']['short_label'])}</strong></td>
                  <td class="num">{fcnt} cơ sở • {vcnt} xe</td>
                  <td class="num">{_fmt_vnd(inv_v)}</td>
                  <td class="num neg">{_fmt_vnd(eco['baseline_teel_vnd'])}</td>
                  <td class="num">{_fmt_vnd(eco['optimized_teel_vnd'])}</td>
                  <td class="num pos">+{_fmt_vnd(eco['net_economic_benefit_vnd'])}</td>
                  <td class="num"><strong>{_esc(eco['roi_multiplier'])}</strong></td>
                </tr>"""
            )

        tx_rows = "".join(
            f"""<tr>
              <td class="mono">{_esc(tx['incident_code'])}</td>
              <td>{_esc(tx['requester_name'])} ({_esc(tx['requester_tier'])})</td>
              <td>{_esc(tx['station_name'])}</td>
              <td class="num">{_fmt_vnd(tx['gross_reference_fare_vnd'])}</td>
              <td class="num">{_esc(tx['platform_take_rate_pct'])}%</td>
              <td class="num pos">+{_fmt_vnd(tx['platform_commission_vnd'])}</td>
              <td class="num">{_fmt_vnd(tx['rescuer_payout_vnd'])}</td>
            </tr>"""
            for tx in (rev.get("transactions") or [])[:15]
        )

        return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <title>Báo Cáo Kinh Tế Vĩ Mô Toàn Hệ Thống — Trung Tâm Chỉ Huy FEC 3.0</title>
  <style>
    body {{ font-family: 'Segoe UI', Inter, Arial, sans-serif; color: #0f172a; background: #f1f5f9; margin: 0; padding: 28px; }}
    .sheet {{ max-width: 1120px; margin: 0 auto; background: #ffffff; border: 1px solid #cbd5e1; border-radius: 14px; padding: 32px; box-shadow: 0 8px 24px rgba(15,23,42,0.08); }}
    .hdr {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 3px solid #1d4ed8; padding-bottom: 18px; margin-bottom: 22px; }}
    .tag {{ display: inline-block; background: #eff6ff; color: #1d4ed8; border: 1px solid #93c5fd; font-size: 11px; font-weight: 800; padding: 3px 10px; border-radius: 999px; }}
    h1 {{ font-size: 21px; margin: 8px 0 4px; color: #0f172a; }}
    h2 {{ font-size: 14px; text-transform: uppercase; color: #1e3a8a; border-left: 4px solid #2563eb; padding-left: 10px; margin: 24px 0 10px; }}
    .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 16px 0; }}
    .kpi {{ background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 10px; padding: 12px 14px; }}
    .kpi .lbl {{ font-size: 11px; color: #475569; font-weight: 600; }}
    .kpi .val {{ font-size: 17px; font-weight: 900; color: #1e3a8a; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 8px; }}
    th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }}
    th {{ background: #e2e8f0; color: #0f172a; font-weight: 700; font-size: 11.5px; }}
    tfoot td {{ background: #f8fafc; font-weight: 900; border-top: 2px solid #0f172a; }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    .mono {{ font-family: Consolas, monospace; }}
    .pos {{ color: #047857; font-weight: 800; }}
    .neg {{ color: #be123c; font-weight: 700; }}
    .print-bar {{ display: flex; justify-content: flex-end; gap: 10px; margin-bottom: 14px; }}
    .btn {{ background: #1d4ed8; color: #fff; border: none; padding: 8px 16px; border-radius: 8px; font-weight: 700; cursor: pointer; text-decoration: none; font-size: 12.5px; }}
    @media print {{ .print-bar {{ display: none; }} body {{ background: #fff; padding: 0; }} .sheet {{ box-shadow: none; border: none; }} }}
  </style>
</head>
<body>
  <div class="sheet">
    <div class="print-bar">
      <a class="btn" style="background:#059669" href="/api/v1/marketplace/consolidated-report?format=csv" onclick="const t=new URLSearchParams(location.search).get('token');if(t&amp;&amp;!this.href.includes('token=')){{this.href+=(this.href.includes('?')?'&amp;':'?')+'token='+encodeURIComponent(t);}}">⬇ Tải CSV Tổng Hợp Toàn Hệ Thống</a>
      <button class="btn" onclick="window.print()">🖨️ In / Lưu PDF Toàn Hệ Thống</button>
    </div>
    <div class="hdr">
      <div>
        <span class="tag">TRUNG TÂM CHỈ HUY TỐI CAO • BÁO CÁO KINH TẾ VĨ MÔ TOÀN HỆ SINH THÁI</span>
        <h1>BÁO CÁO TỔNG HỢP KINH TẾ ĐA DOANH NGHIỆP &amp; SÀN CỨU HỘ ĐÔ THỊ (FEC 3.0)</h1>
        <div style="font-size:12.5px;color:#475569">Tổng hợp dữ liệu điều phối từ <strong>{len(tenants)} Doanh nghiệp &amp; Nhà máy</strong> ({sum_fac} Kho/Nhà máy • {sum_veh} Xe tải) và mạng lưới Trạm Cứu hộ</div>
      </div>
      <div style="text-align:right;font-size:12px;color:#475569">
        <div><strong>BAN CHỈ HUY FEC 3.0</strong></div>
        <div>Chuẩn kiểm toán: SHA-256 &amp; NĐ 13/2023</div>
        <div>Xuất lúc: {now_str}</div>
      </div>
    </div>

    <div class="kpis">
      <div class="kpi">
        <div class="lbl">Tổng Tài Sản Tồn Kho Được Bảo Vệ</div>
        <div class="val">{_fmt_vnd(sum_inv)}</div>
      </div>
      <div class="kpi">
        <div class="lbl">Tổng Lợi Ích Kinh Tế Ròng (Σ NEB Các DN)</div>
        <div class="val pos">+{_fmt_vnd(sum_neb)}</div>
      </div>
      <div class="kpi">
        <div class="lbl">Doanh Thu Hoa Hồng Sàn Cứu Hộ</div>
        <div class="val pos">+{_fmt_vnd(rk['platform_commission_revenue_vnd'])}</div>
      </div>
      <div class="kpi">
        <div class="lbl">Doanh Thu Định Kỳ Gói Plus/Pro/Ultra</div>
        <div class="val">{_fmt_vnd(rk['b2b_mrr_vnd'] + rk['b2c_mrr_vnd'])}/tháng</div>
      </div>
    </div>

    <h2>1. Bảng Hạch Toán Kinh Tế Tổng Hợp Toàn Bộ Các Doanh Nghiệp &amp; Nhà Máy Thành Viên</h2>
    <table>
      <thead>
        <tr>
          <th>Doanh Nghiệp / Nhà Máy</th>
          <th>Gói Đang Dùng</th>
          <th class="num">Quy Mô Tài Sản</th>
          <th class="num">Giá Trị Tồn Kho</th>
          <th class="num">TEEL Thụ Động</th>
          <th class="num">TEEL Sau Điều Phối</th>
          <th class="num">Lợi Ích Ròng (NEB)</th>
          <th class="num">ROI</th>
        </tr>
      </thead>
      <tbody>{''.join(ent_rows_html)}</tbody>
      <tfoot>
        <tr>
          <td colspan="2">TỔNG CỘNG TOÀN HỆ THỐNG ({len(tenants)} ĐƠN VỊ)</td>
          <td class="num">{sum_fac} cơ sở • {sum_veh} xe</td>
          <td class="num">{_fmt_vnd(sum_inv)}</td>
          <td class="num neg">{_fmt_vnd(sum_base)}</td>
          <td class="num">{_fmt_vnd(sum_opt)}</td>
          <td class="num pos">+{_fmt_vnd(sum_neb)}</td>
          <td class="num">{round(sum_avoided / max(1, sum_mit), 1)}x</td>
        </tr>
      </tfoot>
    </table>

    <h2>2. Hạch Toán Mô Hình Kinh Doanh Nền Tảng FEC 3.0 (SaaS + Grab-for-Rescue Commission)</h2>
    <table>
      <tr><th>Nguồn Thu / Quỹ Phân Phối</th><th class="num">Số Tiền (VNĐ)</th><th>Cơ chế Kinh tế học</th></tr>
      <tr><td>Doanh thu thuê bao B2B Doanh nghiệp &amp; Nhà máy (MRR / ARR)</td><td class="num pos">{_fmt_vnd(rk['b2b_mrr_vnd'])}/th ({_fmt_vnd(rk['b2b_arr_vnd'])}/năm)</td><td>{rk['b2b_active_tenants']} doanh nghiệp đang hoạt động</td></tr>
      <tr><td>Doanh thu gói hội viên cá nhân Plus / Pro / Ultra (MRR)</td><td class="num pos">{_fmt_vnd(rk['b2c_mrr_vnd'])}/th</td><td>{rk['b2c_paid_subscribers']} hội viên trả phí</td></tr>
      <tr><td>Tổng giá trị giao dịch cứu hộ qua sàn (Rescue GMV)</td><td class="num">{_fmt_vnd(rk['rescue_gmv_vnd'])}</td><td>Định giá minh bạch theo lộ trình OSM</td></tr>
      <tr><td><strong>Hoa hồng ròng FEC thu về từ Trung tâm cứu hộ ({rk['blended_take_rate_pct']}%)</strong></td><td class="num pos"><strong>+{_fmt_vnd(rk['platform_commission_revenue_vnd'])}</strong></td><td>Hoa hồng nghịch chu kỳ (15% → 8% khi ngập ≥50cm)</td></tr>
      <tr><td>Thu nhập chi trả cho các Trung tâm cứu hộ &amp; Nhà máy chia sẻ bơm</td><td class="num">{_fmt_vnd(rk['rescuer_partner_payout_vnd'])}</td><td>Đảm bảo 85%–92% doanh thu chuyến</td></tr>
      <tr><td>Quỹ CSR An sinh Xã hội tài trợ ca Cứu người 0đ</td><td class="num">{_fmt_vnd(rk['csr_humanitarian_disbursed_vnd'])}</td><td>Trích 2% doanh thu B2B • 0% phí cứu người</td></tr>
    </table>

    <h2>3. Sổ Cái Chi Tiết Các Ca Điều Phối Cứu Hộ &amp; Phân Chia % Hoa Hồng Gần Nhất</h2>
    <table>
      <thead><tr><th>Mã Ca</th><th>Người Đặt &amp; Gói</th><th>Trạm Cứu Hộ</th><th class="num">Giá Chuẩn</th><th class="num">% Phí Sàn</th><th class="num">FEC Thu</th><th class="num">Trạm Nhận</th></tr></thead>
      <tbody>{tx_rows}</tbody>
    </table>
  </div>
</body>
</html>"""

    def export_consolidated_command_csv(self) -> str:
        self.portal.ensure_ecosystem_seeded()
        tenants = list(self.db.scalars(select(EnterpriseTenant).order_by(EnterpriseTenant.created_at.asc())).all())
        lines = [
            "\ufeffMa_DN,Ten_Doanh_Nghiep,Loai_Hinh,Goi_Thue_Bao,Phi_Thang_VND,So_Co_So,So_Xe,Ton_Kho_VND,Baseline_TEEL_VND,Optimized_TEEL_VND,Net_Benefit_NEB_VND,ROI"
        ]
        for t in tenants:
            ws = self.portal.get_tenant_workspace(t.id)
            eco = ws["optimization"]["economics"]
            inv_v = sum(int(f["inventory_value_vnd"] or 0) for f in ws["facilities"])
            safe_name = t.company_name.replace(",", " -")
            lines.append(
                f"{t.tenant_code},{safe_name},{t.business_type},{t.subscription_tier},{t.monthly_fee_vnd},"
                f"{len(ws['facilities'])},{len(ws['vehicles'])},{inv_v},"
                f"{eco['baseline_teel_vnd']},{eco['optimized_teel_vnd']},{eco['net_economic_benefit_vnd']},{eco['roi_multiplier']}"
            )
        return "\n".join(lines)
