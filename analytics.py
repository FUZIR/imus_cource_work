class Analytics:
    """T_k = (1/μ) / ((1 − σ_{k−1})(1 − σ_k)), σ_k = (λ1 + … + λk)/μ; лише resume."""

    @staticmethod
    def effective_load(rates: tuple[float, ...], mu: float) -> float:
        """ρ_eff = λ1/μ + λ2/(μ−λ1) + λ3/(μ−λ1−λ2) -- навантаження в режимі repeat."""
        load, higher = 0.0, 0.0  # higher -- сумарна інтенсивність вищих класів
        for rate in rates:
            if mu - higher <= 0:
                return float("inf")
            load += rate / (mu - higher)
            higher += rate
        return load

    @staticmethod
    def sojourn_times(rates: tuple[float, ...], mu: float) -> list[float]:
        result, sigma_prev = [], 0.0
        for rate in rates:
            sigma = sigma_prev + rate / mu
            result.append((1 / mu) / ((1 - sigma_prev) * (1 - sigma)))
            sigma_prev = sigma
        return result
