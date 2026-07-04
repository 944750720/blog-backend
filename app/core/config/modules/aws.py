from app.core.config.base import EnvSettings


class AWSSettings(EnvSettings):
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_REGION: str = "ap-northeast-1"
    S3_BUCKET: str = ""
    CDN_BASE_URL: str = ""
