"""Hausa vendor boundary for a later sandbox trial. No network implementation."""
from typing import Protocol
from farmer_preview import message, NAMES, HEALTHY


class HausaVoice(Protocol):
    def synthesize(self, *, text: str, language: str) -> bytes: ...


def test_clip(code, provider: HausaVoice):
    """Only fixed review copy may cross this boundary. No free text or photos."""
    if code not in (*NAMES,HEALTHY,None):
        raise ValueError('No matching script')
    copy=message(code,'ha')
    audio=provider.synthesize(text=' '.join(filter(None,copy.values())),language='ha')
    if not isinstance(audio,bytes) or not 0<len(audio)<=4*1024*1024:
        raise ValueError('Invalid audio response')
    return audio
