"""The Timestral model on the PC (time series forecasting, 209M parameters, folder models/timeseries_forecasting/TIMESTRAL).
It is not a block: timestral.py uses it. A single model for the whole program (Modello), loaded at the first use on the GPU
if there is one (CUDA), otherwise on the CPU; the forecasts go one at a time (lock: overlapping them on the GPU gains
nothing and they last milliseconds); after INATTIVO_S seconds without forecasts it is unloaded and frees the GPU memory.

The libraries (timestral, torch, numpy) are imported only at the first use: the program starts just the same without them.
    disponibile() -> (True, "") | (False, reason)   folder with config.json and model.safetensors, libraries installed
    prevedi(history, horizon, covariates) -> (quantiles [horizon][Q], levels)
    stato() -> {"caricato", "dispositivo", "cartella", "memoria_mib"}   memory: measured (gpu_pc) after the first use"""
from . import gestore_pc
from .gestore_pc import INATTIVO_S      # 15 minutes without forecasts: it is unloaded

__all__ = ["INATTIVO_S", "FILE_MODELLO", "Modello"]  # it: names

FILE_MODELLO = ("config.json", "model.safetensors")
VARIANTE = "timestral"                 # a single model, right in its folder


def _carica_vero(cartella):
    """(forecaster, device) with the real libraries: GPU if there is one."""
    import torch
    from timestral import TimestralForecaster
    dispositivo = "cuda" if torch.cuda.is_available() else "cpu"
    return TimestralForecaster.from_pretrained(str(cartella), device=dispositivo), dispositivo


class Modello(gestore_pc.Gestore):
    def __init__(self, cartella, log=lambda t: None, inattivo_s=INATTIVO_S, carica=_carica_vero, **k):
        super().__init__("Timestral", cartella, {VARIANTE: FILE_MODELLO}, carica, librerie=("timestral", "torch", "numpy"),
                         log=log, inattivo_s=inattivo_s, sottocartelle={VARIANTE: "."},
                         installa="python -m pip install git+https://github.com/mistralai/timestral.git",
                         dove="models/timeseries_forecasting/TIMESTRAL", **k)

    def _carica_variante(self, cartella, variante):
        return self._carica(cartella)

    def disponibile(self, variante=VARIANTE):
        return super().disponibile(variante)

    def stato(self):
        s = super().stato()
        return {"caricato": bool(s["caricati"]), "dispositivo": s["dispositivo"],  # it: keys
                "cartella": str(self.cartella() or ""),  # it: key
                "memoria_mib": s["memoria_mib"].get(VARIANTE)}

    def prevedi(self, storia, orizzonte, covariate=None):
        """(quantiles: one row per step with one value per level, levels) of the series storia (list of floats, nan for the
        gaps); covariate: lists as long as the history (past covariates) or None."""
        import numpy as np
        contesto = np.asarray(storia, dtype=np.float32)[None, None, :]
        passate = np.asarray(covariate, dtype=np.float32)[None, :, :] if covariate else None

        def previsione(m):
            try:
                return m.forecast(contesto, prediction_length=int(orizzonte), past_covariates=passate)
            except AssertionError as exc:  # this is how timestral checks its inputs
                raise ValueError(str(exc)) from None
        f = self.usa(VARIANTE, previsione)
        q = f.quantiles
        q = q.detach().float().cpu().numpy() if hasattr(q, "detach") else np.asarray(q, dtype=np.float64)
        return q[0, 0].tolist(), tuple(float(x) for x in f.quantile_levels)
