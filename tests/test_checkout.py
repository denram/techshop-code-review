"""Testes unitários para o módulo de checkout.

Estrutura obrigatória AAA (Arrange, Act, Assert) conforme DIRETRIZES_IA.md.
"""

import pytest

from src.checkout import (
    CheckoutService,
    FakePaymentGateway,
    PricingService,
    StockService,
)
from src.models import CartItem, CheckoutRequest, CheckoutResult, Product


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def product_a() -> Product:
    """Produto de R$ 100,00 para uso nos testes."""
    return Product(id=1, name="Produto A", price=100.0)


@pytest.fixture()
def product_b() -> Product:
    """Produto de R$ 50,00 para uso nos testes."""
    return Product(id=2, name="Produto B", price=50.0)


@pytest.fixture()
def service() -> CheckoutService:
    """CheckoutService com dependências reais (exceto gateway simulado)."""
    return CheckoutService(
        stock_service=StockService(),
        pricing_service=PricingService(),
        payment_gateway=FakePaymentGateway(),
    )


# ---------------------------------------------------------------------------
# StockService
# ---------------------------------------------------------------------------


class TestStockService:
    def test_validate_returns_none_when_stock_is_sufficient(self, product_a: Product) -> None:
        # Arrange
        stock = StockService()
        items = [CartItem(product=product_a, quantity=5)]

        # Act
        result = stock.validate(items)

        # Assert
        assert result is None

    def test_validate_returns_error_when_quantity_exceeds_limit(self, product_a: Product) -> None:
        # Arrange
        stock = StockService()
        items = [CartItem(product=product_a, quantity=11)]

        # Act
        result = stock.validate(items)

        # Assert
        assert result is not None
        assert "Produto A" in result


# ---------------------------------------------------------------------------
# PricingService
# ---------------------------------------------------------------------------


class TestPricingService:
    def test_calculate_adds_shipping_fee(self, product_a: Product) -> None:
        # Arrange
        pricing = PricingService()
        items = [CartItem(product=product_a, quantity=1)]  # R$ 100

        # Act
        total = pricing.calculate(items, is_vip=False)

        # Assert
        assert total == 115.50  # 100 + 15.50 de frete, sem desconto (abaixo de R$ 200)

    def test_calculate_applies_standard_discount_above_threshold(self, product_a: Product) -> None:
        # Arrange
        pricing = PricingService()
        items = [CartItem(product=product_a, quantity=2)]  # R$ 200 + frete = R$ 215.50

        # Act
        total = pricing.calculate(items, is_vip=False)

        # Assert
        assert total == round(215.50 * 0.95, 2)

    def test_calculate_applies_vip_discount_above_threshold(self, product_a: Product) -> None:
        # Arrange
        pricing = PricingService()
        items = [CartItem(product=product_a, quantity=2)]  # R$ 200 + frete = R$ 215.50

        # Act
        total = pricing.calculate(items, is_vip=True)

        # Assert
        assert total == round(215.50 * 0.85, 2)

    def test_calculate_no_discount_below_threshold(self, product_b: Product) -> None:
        # Arrange
        pricing = PricingService()
        items = [CartItem(product=product_b, quantity=1)]  # R$ 50 + frete = R$ 65.50

        # Act
        total = pricing.calculate(items, is_vip=True)

        # Assert
        assert total == 65.50  # sem desconto mesmo sendo VIP


# ---------------------------------------------------------------------------
# CheckoutService
# ---------------------------------------------------------------------------


class TestCheckoutService:
    def test_process_returns_success_for_valid_request(
        self, service: CheckoutService, product_a: Product
    ) -> None:
        # Arrange
        request = CheckoutRequest(
            user_id=42,
            is_vip=False,
            cart_items=[CartItem(product=product_a, quantity=1)],
        )

        # Act
        result = service.process(request)

        # Assert
        assert result.success is True
        assert result.transaction_id is not None
        assert result.error is None

    def test_process_returns_error_for_empty_cart(self, service: CheckoutService) -> None:
        # Arrange
        request = CheckoutRequest(user_id=42, is_vip=False, cart_items=[])

        # Act
        result = service.process(request)

        # Assert
        assert result.success is False
        assert result.error == "empty_cart"

    def test_process_returns_error_when_stock_is_insufficient(
        self, service: CheckoutService, product_a: Product
    ) -> None:
        # Arrange
        request = CheckoutRequest(
            user_id=42,
            is_vip=False,
            cart_items=[CartItem(product=product_a, quantity=99)],
        )

        # Act
        result = service.process(request)

        # Assert
        assert result.success is False
        assert result.error is not None
        assert "Produto A" in result.error

    def test_process_result_is_checkout_result_instance(
        self, service: CheckoutService, product_a: Product
    ) -> None:
        # Arrange
        request = CheckoutRequest(
            user_id=1,
            is_vip=True,
            cart_items=[CartItem(product=product_a, quantity=1)],
        )

        # Act
        result = service.process(request)

        # Assert
        assert isinstance(result, CheckoutResult)
