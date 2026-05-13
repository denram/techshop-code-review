"""Módulo de processamento de checkout da TechShop.

Responsabilidades divididas em serviços coesos seguindo SRP:
- StockService: verifica disponibilidade de estoque.
- PricingService: calcula subtotal, frete e desconto.
- PaymentGateway: abstração para integração com gateway de pagamento (DIP).
- CheckoutService: orquestra os serviços acima.
"""

import logging
import os
from abc import ABC, abstractmethod

from src.models import CartItem, CheckoutRequest, CheckoutResult, PaymentPayload

logger = logging.getLogger(__name__)

SHIPPING_FEE: float = 15.50
DISCOUNT_THRESHOLD: float = 200.0
VIP_DISCOUNT_RATE: float = 0.15
STANDARD_DISCOUNT_RATE: float = 0.05
STOCK_LIMIT: int = 10


# ---------------------------------------------------------------------------
# Stock
# ---------------------------------------------------------------------------


class StockService:
    """Verifica a disponibilidade de estoque para itens do carrinho."""

    def validate(self, items: list[CartItem]) -> str | None:
        """Verifica se todos os itens possuem estoque suficiente.

        Args:
            items: Lista de itens do carrinho a verificar.

        Returns:
            Mensagem de erro se algum item estiver sem estoque, None caso contrário.
        """
        for item in items:
            if item.quantity > STOCK_LIMIT:
                logger.warning("Estoque insuficiente para o produto id=%d", item.product.id)
                return f"Estoque insuficiente para o produto '{item.product.name}'"
        return None


# ---------------------------------------------------------------------------
# Pricing
# ---------------------------------------------------------------------------


class PricingService:
    """Calcula o valor final do pedido, incluindo frete e desconto."""

    def calculate(self, items: list[CartItem], is_vip: bool) -> float:
        """Calcula o total com frete e desconto aplicados.

        Args:
            items: Itens do carrinho.
            is_vip: Indica se o usuário tem desconto VIP.

        Returns:
            Valor final arredondado em duas casas decimais.
        """
        subtotal = sum(item.product.price * item.quantity for item in items)
        total = subtotal + SHIPPING_FEE
        total = self._apply_discount(total, is_vip)
        return round(total, 2)

    def _apply_discount(self, total: float, is_vip: bool) -> float:
        """Aplica desconto VIP ou padrão quando o total supera o limite.

        Args:
            total: Valor com frete antes do desconto.
            is_vip: Indica status VIP do usuário.

        Returns:
            Valor após aplicação do desconto.
        """
        if total <= DISCOUNT_THRESHOLD:
            return total
        rate = VIP_DISCOUNT_RATE if is_vip else STANDARD_DISCOUNT_RATE
        return total * (1 - rate)


# ---------------------------------------------------------------------------
# Payment Gateway (DIP — depende de abstração, não de implementação concreta)
# ---------------------------------------------------------------------------


class PaymentGateway(ABC):
    """Interface para integração com gateways de pagamento."""

    @abstractmethod
    def charge(self, payload: PaymentPayload) -> CheckoutResult:
        """Processa a cobrança junto ao gateway.

        Args:
            payload: Dados da transação (sem informações brutas de cartão).

        Returns:
            Resultado do processamento de pagamento.
        """


class FakePaymentGateway(PaymentGateway):
    """Implementação simulada do gateway — uso exclusivo em testes e desenvolvimento."""

    def charge(self, payload: PaymentPayload) -> CheckoutResult:
        """Simula aprovação de pagamento para fins de desenvolvimento.

        Args:
            payload: Dados da transação simulada.

        Returns:
            Resultado simulado com transação aprovada.
        """
        logger.debug("Gateway simulado: cobrando user_id=%d", payload.user_id)
        return CheckoutResult(success=True, transaction_id="fake-txn-xyz123")


class HttpPaymentGateway(PaymentGateway):
    """Gateway de pagamento real via HTTP.

    A URL e credenciais são lidas de variáveis de ambiente — nunca hardcoded.
    """

    def __init__(self) -> None:
        self._api_url: str = os.environ["PAYMENT_API_URL"]

    def charge(self, payload: PaymentPayload) -> CheckoutResult:
        """Envia a cobrança para a API de pagamento configurada.

        Args:
            payload: Dados da transação. O campo payment_token é um token opaco
                     gerado pelo SDK do gateway no frontend — dados brutos de cartão
                     jamais chegam ao backend.

        Returns:
            Resultado do processamento retornado pelo gateway.
        """
        import httpx  # importação local para não exigir a dependência em testes

        logger.info("Enviando cobrança: user_id=%d", payload.user_id)
        response = httpx.post(self._api_url, json=payload.model_dump(), timeout=10.0)

        if response.status_code == 200:
            data = response.json()
            return CheckoutResult(success=True, transaction_id=data["transacao_id"])

        logger.error("Gateway retornou status=%d para user_id=%d", response.status_code, payload.user_id)
        return CheckoutResult(success=False, error="gateway_error")


# ---------------------------------------------------------------------------
# Checkout Service (orquestrador)
# ---------------------------------------------------------------------------


class CheckoutService:
    """Orquestra o fluxo completo de checkout.

    Recebe dependências injetadas (DIP), permitindo substituição de qualquer
    serviço sem alterar a lógica de orquestração.
    """

    def __init__(
        self,
        stock_service: StockService,
        pricing_service: PricingService,
        payment_gateway: PaymentGateway,
    ) -> None:
        """Inicializa o serviço com suas dependências.

        Args:
            stock_service: Serviço de validação de estoque.
            pricing_service: Serviço de cálculo de preço.
            payment_gateway: Gateway de pagamento a ser utilizado.
        """
        self._stock = stock_service
        self._pricing = pricing_service
        self._gateway = payment_gateway

    def process(self, request: CheckoutRequest) -> CheckoutResult:
        """Executa o fluxo completo de checkout.

        Args:
            request: Dados validados do pedido (usuário + itens do carrinho).

        Returns:
            Resultado do checkout com ID de transação em caso de sucesso,
            ou descrição do erro em caso de falha.
        """
        if not request.cart_items:
            return CheckoutResult(success=False, error="empty_cart")

        stock_error = self._stock.validate(request.cart_items)
        if stock_error:
            return CheckoutResult(success=False, error=stock_error)

        total = self._pricing.calculate(request.cart_items, request.is_vip)

        payload = PaymentPayload(
            user_id=request.user_id,
            total_amount=total,
            payment_token=os.environ.get("PAYMENT_TOKEN", ""),
        )

        result = self._gateway.charge(payload)
        if result.success:
            logger.info("Checkout concluído: user_id=%d transaction_id=%s", request.user_id, result.transaction_id)
        else:
            logger.error("Checkout falhou: user_id=%d error=%s", request.user_id, result.error)

        return result
