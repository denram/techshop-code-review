from pydantic import BaseModel, Field


class Product(BaseModel):
    """Representa um produto disponível no catálogo."""

    id: int
    name: str
    price: float


class CartItem(BaseModel):
    """Representa um item dentro do carrinho de compras."""

    product: Product
    quantity: int


class CheckoutRequest(BaseModel):
    """Dados necessários para iniciar um checkout.

    Attributes:
        user_id: Identificador do usuário autenticado.
        is_vip: Indica se o usuário possui status VIP.
        cart_items: Lista de itens presentes no carrinho.
    """

    user_id: int
    is_vip: bool
    cart_items: list[CartItem] = Field(default_factory=list)


class PaymentPayload(BaseModel):
    """Payload enviado ao gateway de pagamento.

    Attributes:
        user_id: Identificador do usuário pagante.
        total_amount: Valor total da transação, já com frete e descontos.
        payment_token: Token opaco gerado pelo gateway (nunca dados brutos de cartão).
    """

    user_id: int
    total_amount: float
    payment_token: str


class CheckoutResult(BaseModel):
    """Resultado de um processamento de checkout.

    Attributes:
        success: Indica se o checkout foi concluído com sucesso.
        transaction_id: ID da transação retornado pelo gateway (apenas em sucesso).
        error: Descrição do erro (apenas em falha).
    """

    success: bool
    transaction_id: str | None = None
    error: str | None = None
