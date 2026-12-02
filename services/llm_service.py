"""
LLM Service - Factory for creating LLM instances based on configuration
"""
import logging
from typing import Optional, Dict, Any
from config import settings

logger = logging.getLogger("llm-service")

def get_llm(temperature: float = 0, model_name: Optional[str] = None, purpose: str = "general"):
    """
    Factory function to get a configured LLM based on settings
    
    Args:
        temperature: Temperature setting for the LLM
        model_name: Specific model to use (overrides defaults)
        purpose: What the LLM will be used for ("general", "summarization", "multilingual")
        
    Returns:
        A configured LLM instance
    """
    provider = settings.LLM_PROVIDER.lower()
    
    if provider == "openai":
        return get_openai_llm(temperature, model_name)
    elif provider == "ollama":
        return get_ollama_llm(temperature, model_name, purpose)
    elif provider == "groq":
        return get_groq_llm(temperature, model_name)
    elif provider == "gemini":
        return get_gemini_llm(temperature, model_name)
    elif provider == "nvidia":
        return get_nvidia_llm(temperature, model_name)
    else:
        raise ValueError(f"Unsupported LLM provider: {provider}")

def get_nvidia_llm(temperature: float = 0, model_name: Optional[str] = None):
    """Get an NVIDIA NIM OpenAI-compatible LLM client."""
    if not settings.NVIDIA_API_KEY or not settings.NVIDIA_API_KEY.strip():
        raise ValueError("Set NVIDIA_API_KEY in your local .env file and restart the server to use NVIDIA.")
    from langchain_openai import ChatOpenAI
    import ssl
    from httpx import TransportError

    target_model = model_name or settings.NVIDIA_MODEL
    llm = ChatOpenAI(
        base_url=settings.NVIDIA_API_BASE,
        api_key=settings.NVIDIA_API_KEY,
        model=target_model,
        temperature=temperature,
        timeout=60,
        max_retries=2,
    )
    return llm.with_retry(
        retry_if_exception_type=(TransportError, ssl.SSLError, ConnectionError, TimeoutError),
        stop_after_attempt=2,
    )

def get_gemini_llm(temperature: float = 0, model_name: Optional[str] = None):
    """Get a Gemini Developer API client using the local configured key."""
    if not settings.GOOGLE_API_KEY or not settings.GOOGLE_API_KEY.strip():
        raise ValueError("Set GOOGLE_API_KEY in your local .env file and restart the server to use Gemini.")
    from langchain_google_genai import ChatGoogleGenerativeAI
    import ssl
    from httpx import TransportError

    target_model = model_name or settings.GEMINI_MODEL
    llm = ChatGoogleGenerativeAI(
        model=target_model,
        api_key=settings.GOOGLE_API_KEY,
        vertexai=False,
        temperature=None if target_model == "gemini-3.5-flash-lite" else temperature,
        timeout=60,
        max_retries=2,
    )
    # SDK status-code retries do not cover all interrupted TLS connections.
    return llm.with_retry(
        retry_if_exception_type=(TransportError, ssl.SSLError, ConnectionError, TimeoutError),
        stop_after_attempt=2,
    )

def get_openai_llm(temperature: float = 0, model_name: Optional[str] = None):
    """Get an OpenAI LLM instance"""
    try:
        from langchain_openai import ChatOpenAI
        
        return ChatOpenAI(
            model=model_name or "gpt-4o",
            temperature=temperature
        )
    except ImportError:
        logger.error("langchain_openai not installed. Run: pip install langchain-openai")
        raise

def get_groq_llm(temperature: float = 0, model_name: Optional[str] = None):
    """Get a Groq LLM instance"""
    try:
        from langchain_groq import ChatGroq
        target_model = model_name or settings.GROQ_MODEL
        if not target_model or "llama-3.3-70b-versatile" in target_model:
            target_model = "groq/compound-mini"

        return ChatGroq(
            model=target_model,
            api_key=settings.GROQ_API_KEY,
            temperature=temperature
        )
    except ImportError:
        logger.error("langchain_groq not installed. Run: pip install langchain-groq")
        raise

def get_ollama_llm(temperature: float = 0, model_name: Optional[str] = None, purpose: str = "general", format_schema: Optional[Dict] = None):
    """Get an Ollama LLM instance"""
    try:
        # Try new import first
        try:
            from langchain_ollama import ChatOllama
            
            if not model_name:
                if purpose == "summarization":
                    model_name = settings.OLLAMA_SUMMARIZATION_MODEL
                elif purpose == "multilingual":
                    model_name = settings.OLLAMA_MULTILINGUAL_MODEL
                else:
                    model_name = settings.OLLAMA_MODEL
            
            logger.info(f"Creating ChatOllama with model: {model_name}, purpose: {purpose}")
            
            # Use format parameter for structured output
            return ChatOllama(
                base_url=settings.OLLAMA_API_BASE,
                model=model_name,
                temperature=temperature,
                format=format_schema,  # This is the correct parameter
                timeout=120.0
            )
            
        except ImportError:
            # Fall back to old import
            from langchain_ollama.llms import OllamaLLM
            
            if not model_name:
                if purpose == "summarization":
                    model_name = settings.OLLAMA_SUMMARIZATION_MODEL
                elif purpose == "multilingual":
                    model_name = settings.OLLAMA_MULTILINGUAL_MODEL
                else:
                    model_name = settings.OLLAMA_MODEL
            
            logger.info(f"Creating OllamaLLM with model: {model_name}, purpose: {purpose}")
            
            # OllamaLLM doesn't support format parameter
            return OllamaLLM(
                base_url=settings.OLLAMA_API_BASE,
                model=model_name,
                temperature=temperature,
                timeout=120.0
            )
            
    except ImportError:
        logger.error("langchain_ollama not installed. Run: pip install langchain-ollama")
        raise

def create_chat_prompt_template(system_prompt, user_prompt, use_simple_format=False):
    """Create a chat prompt template with Ollama optimization"""
    try:
        from langchain_core.prompts import ChatPromptTemplate
        from langchain_core.messages import SystemMessage

        if settings.LLM_PROVIDER == "ollama" and use_simple_format:
            # Simplified format for Ollama
            combined_prompt = f"{system_prompt}\n\n{user_prompt}"
            return ChatPromptTemplate.from_template(combined_prompt)
        else:
            # System prompts here are already fully rendered Python strings (no
            # runtime variables to fill in) and often contain literal JSON example
            # braces — passing them as a plain SystemMessage skips LangChain's own
            # template parsing entirely, avoiding "nested replacement fields" errors
            # on those braces. Only the human/user prompt needs real templating.
            return ChatPromptTemplate.from_messages([
                SystemMessage(content=system_prompt),
                ("human", user_prompt)
            ])
    except ImportError:
        logger.error("langchain_core not installed")
        raise

def create_output_parser():
    """
    Create an appropriate output parser based on the LLM provider

    Returns:
        A configured output parser
    """
    try:
        from langchain_core.output_parsers import JsonOutputParser

        class RobustJsonOutputParser(JsonOutputParser):
            """Strips any conversational preamble/trailing text some models add
            before/after the JSON object (e.g. "Here is the summary:\\n\\n{...}"),
            which otherwise breaks strict JSON parsing."""
            def parse(self, text: str):
                start = text.find('{')
                end = text.rfind('}')
                if start != -1 and end != -1 and end > start:
                    text = text[start:end + 1]
                return super().parse(text)

        return RobustJsonOutputParser()
    except ImportError:
        logger.error("langchain_core not installed. Run: pip install langchain-core")
        raise
