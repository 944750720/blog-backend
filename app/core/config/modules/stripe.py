from app.core.config.base import EnvSettings


class StripeSettings(EnvSettings):
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    PAYMENT_SUCCESS_URL: str = "http://localhost:3000/coffee/success"
    PAYMENT_CANCEL_URL: str = "http://localhost:3000/coffee/cancel"
