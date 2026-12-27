"""Składniki kwotowe zapisanej faktury — wspólne dla rozbicia kosztów, porównania rok do roku
i oceny prognoz. Czysta logika, bez I/O."""
from __future__ import annotations

from typing import Optional


def _recon_zoned(inv: dict, peak_field: str, offpeak_field: str) -> Optional[float]:
    """Reconstruct a variable component's monthly amount from rate × kWh when
    the parser didn't capture the 'wartość netto' column directly."""
    rp, ro = inv.get(peak_field), inv.get(offpeak_field)
    if rp is None and ro is None:
        return None
    ip = inv.get('imported_kwh_peak') or 0.0
    io = inv.get('imported_kwh_offpeak') or 0.0
    return round((rp or 0.0) * ip + (ro or 0.0) * io, 2)


def _recon_flat(inv: dict, rate_field: str) -> Optional[float]:
    """Reconstruct a component whose rate is identical across zones (OZE,
    jakościowa, kogeneracja) — rate × total imported kWh."""
    rate = inv.get(rate_field)
    kwh = inv.get('imported_kwh')
    if rate is None or kwh is None:
        return None
    return round(rate * kwh, 2)


# A stored 'wartość netto' amount is treated as unusable — not just missing —
# when a rate×kWh reconstruction is available and the stored figure is far
# below what the rate implies. Confirmed real case (docs/AUDIT_2026_08_10.md,
# caught during 0.35.4's own post-release verification): 2023-12's
# energy_amount_net parsed to ~1.0 PLN net on a 1703 kWh month whose own
# energy_peak_net rate (0.698 PLN/kWh) implies ~1189 PLN — a parser artifact
# for that specific old-format invoice, not a genuine near-zero energy
# charge (energy is never a rounding error on a bill this size). 0.2 leaves
# ample room for legitimately small amounts in low-import months, which
# _build_rate_trend separately flags via _LOW_VOLUME_KWH rather than
# excluding here.
_IMPLAUSIBLE_STORED_RATIO = 0.2


def _pick_amount(inv: dict, amount_field: str, fallback) -> tuple[Optional[float], bool]:
    """Pick the best-known monthly amount for a cost component.

    Returns (amount, reconstructed). Prefers the stored amount field unless a
    rate×kWh reconstruction is available AND the stored figure is below
    _IMPLAUSIBLE_STORED_RATIO of it — see the constant's docstring above.
    fallback=None (fixed fees, which ARE the amount — there's no per-kWh rate
    to reconstruct from) always returns the stored value as-is.
    """
    stored = inv.get(amount_field)
    if fallback is None:
        return stored, False
    recon = fallback(inv)
    if stored is None:
        return recon, recon is not None
    if recon is not None and recon > 0 and stored < _IMPLAUSIBLE_STORED_RATIO * recon:
        return recon, True
    return stored, False


# Ordered energia → dystrybucja zmienna → opłaty stałe → opłaty dodatkowe, so the
# breakdown table/chart reads as a natural cost narrative top-to-bottom.
# (key, polish label, amount field on the stored invoice record, fallback fn or None)
_COST_COMPONENTS = [
    ('energia', 'Energia', 'energy_amount_net',
     lambda inv: _recon_zoned(inv, 'energy_peak_net', 'energy_offpeak_net')),
    ('dist_var', 'Składnik zmienny sieciowy', 'dist_var_amount_net',
     lambda inv: _recon_zoned(inv, 'dist_var_peak_net', 'dist_var_offpeak_net')),
    ('jakosciowa', 'Stawka jakościowa', 'dist_jakosciowa_amount_net',
     lambda inv: _recon_flat(inv, 'dist_jakosciowa_net')),
    ('oze', 'Opłata OZE', 'dist_oze_amount_net',
     lambda inv: _recon_flat(inv, 'dist_oze_net')),
    ('kogeneracja', 'Opłata kogeneracyjna', 'dist_kogeneracja_amount_net',
     lambda inv: _recon_flat(inv, 'dist_kogeneracja_net')),
    ('mocowa', 'Opłata mocowa', 'fixed_mocowa_net', None),
    ('abonament', 'Abonament', 'fixed_abonament_net', None),
    ('staly_sieciowy', 'Składnik stały sieciowy', 'fixed_stalysieciowy_net', None),
    ('przejsciowa', 'Opłata przejściowa', 'oplata_przejsciowa_net', None),
    ('handlowa', 'Opłata handlowa', 'oplata_handlowa_net', None),
    ('akcyza', 'Akcyza', 'akcyza_net', None),
]
