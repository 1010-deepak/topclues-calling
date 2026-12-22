import os
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables or .env file.

    All external API keys default to empty strings so the app can boot, pass
    health checks, and run tests before credentials are provisioned.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_env: str = "development"
    log_level: str = "INFO"
    cron_secret: str = ""
    mcp_auth_token: str = ""
    dashboard_token: str = ""
    app_base_url: str = ""
    bridge_shared_secret: str = ""

    # IST Calling Hours (9:30 AM - 8:00 PM IST)
    calling_start_hour: int = 9
    calling_start_minute: int = 30
    calling_end_hour: int = 20
    calling_end_minute: int = 0
    max_call_attempts: int = 3

    # Google Sheets
    google_sheet_id: str = ""
    google_service_account_file: str = "service_account.json"
    google_service_account_json: str = ""
    google_service_account_email: str = ""
    google_private_key: str = ""

    # Google ADK / Gemini
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Fast2SMS WhatsApp API
    fast2sms_api_key: str = ""
    fast2sms_template_id: str = ""
    fast2sms_phone_number_id: str = ""
    fast2sms_api_url: str = "https://www.fast2sms.com/dev/whatsapp"

    # Twilio Voice + Media Streams
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""
    voice_stream_wss_url: str = ""
    twilio_validate_signature: bool = True

    # Meta Lead Ads & Graph API (legacy stack)
    meta_verify_token: str = "topclues-verify-token"
    meta_app_secret: str = ""
    meta_page_access_token: str = ""
    meta_graph_api_version: str = "v21.0"

    # ElevenLabs (Conversational AI legacy + Flash v2.5 TTS for voice bridge)
    elevenlabs_api_key: str = ""
    elevenlabs_agent_id: str = ""
    elevenlabs_agent_phone_number_id: str = ""
    elevenlabs_webhook_secret: str = ""
    elevenlabs_voice_id: str = ""
    elevenlabs_tts_model: str = "eleven_flash_v2_5"

    # Wati WhatsApp Business API (legacy stack)
    wati_api_endpoint: str = ""
    wati_api_token: str = ""
    wati_broadcast_name: str = "ai_voice_followup"
    whatsapp_template_qualified: str = "lead_qualified_followup"
    whatsapp_template_callback: str = "lead_callback_confirmation"

    @property
    def has_sheet_credentials(self) -> bool:
        return bool(
            self.google_service_account_json
            or (self.google_service_account_email and self.google_private_key)
            or (self.google_service_account_file and os.path.exists(self.google_service_account_file))
        )

    def missing_keys(self) -> list[str]:
        """Return a list of external credential names that are not yet configured."""
        checks = {
            "GOOGLE_SHEET_ID": self.google_sheet_id,
            "GOOGLE_SERVICE_ACCOUNT": self.has_sheet_credentials,
            "GEMINI_API_KEY": self.gemini_api_key,
            "FAST2SMS_API_KEY": self.fast2sms_api_key,
            "FAST2SMS_TEMPLATE_ID": self.fast2sms_template_id,
            "TWILIO_ACCOUNT_SID": self.twilio_account_sid,
            "TWILIO_AUTH_TOKEN": self.twilio_auth_token,
            "TWILIO_PHONE_NUMBER": self.twilio_phone_number,
            "VOICE_STREAM_WSS_URL": self.voice_stream_wss_url,
            "ELEVENLABS_API_KEY": self.elevenlabs_api_key,
            "ELEVENLABS_VOICE_ID": self.elevenlabs_voice_id,
            "META_APP_SECRET": self.meta_app_secret,
            "META_PAGE_ACCESS_TOKEN": self.meta_page_access_token,
            "ELEVENLABS_AGENT_ID": self.elevenlabs_agent_id,
            "ELEVENLABS_AGENT_PHONE_NUMBER_ID": self.elevenlabs_agent_phone_number_id,
            "WATI_API_ENDPOINT": self.wati_api_endpoint,
            "WATI_API_TOKEN": self.wati_api_token,
        }
        missing = []
        for name, val in checks.items():
            if not val:
                missing.append(name)
        return missing


@lru_cache
def get_settings() -> Settings:
    return Settings()
