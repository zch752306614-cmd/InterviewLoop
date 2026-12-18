"""Response DTO, analogous to a Java DTO with Bean Validation annotations."""

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Health check response schema exposed through OpenAPI."""

    status: str = Field(default="ok", description="服务状态")
    app: str = Field(description="应用名称")
    version: str = Field(description="应用版本")
    env: str = Field(description="运行环境")
