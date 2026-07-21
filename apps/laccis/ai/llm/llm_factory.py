"""
laccis/vector_pipeline/llm/llm_factory.py — provider-agnostic LLM factory.

Heavy provider imports are inside the branch that needs them so Django boots
without every LangChain adapter installed.
"""

import logging
import os

from apps.laccis.ai.config.settings import (
    AWS_REGION,
    BEDROCK_MODEL,
    LLM_API_KEY,
    LLM_MODEL,
    LLM_PROVIDER,
    LLM_TEMPERATURE,
)

logger = logging.getLogger(__name__)


def get_llm_instance():
    """Return a LangChain chat model based on LLM_PROVIDER."""
    provider = (LLM_PROVIDER or "").strip().lower()

    if provider == "bedrock":
        import boto3
        from langchain_aws import ChatBedrockConverse

        bedrock_client = boto3.client(
            "bedrock-runtime",
            region_name=AWS_REGION,
            aws_access_key_id=os.getenv("LACCIS_AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("LACCIS_AWS_SECRET_ACCESS_KEY"),
        )
        return ChatBedrockConverse(
            model=BEDROCK_MODEL,
            region_name=AWS_REGION,
            temperature=LLM_TEMPERATURE,
            client=bedrock_client,
        )

    if not LLM_API_KEY:
        raise ValueError("LLM_API_KEY is not set (LACCIS_MISTRAL_API_KEY empty).")

    if provider == "mistral":
        from langchain_mistralai import ChatMistralAI

        return ChatMistralAI(
            model=LLM_MODEL,
            mistral_api_key=LLM_API_KEY,
            temperature=LLM_TEMPERATURE,
        )

    if provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=LLM_MODEL, api_key=LLM_API_KEY, temperature=LLM_TEMPERATURE)

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model=LLM_MODEL, api_key=LLM_API_KEY, temperature=LLM_TEMPERATURE)

    if provider in ("google", "gemini"):
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=LLM_MODEL, google_api_key=LLM_API_KEY, temperature=LLM_TEMPERATURE
        )

    if provider == "groq":
        from langchain_groq import ChatGroq

        return ChatGroq(model=LLM_MODEL, api_key=LLM_API_KEY, temperature=LLM_TEMPERATURE)

    raise ValueError(f"Unsupported LLM provider: {provider}")
