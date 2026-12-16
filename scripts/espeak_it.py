"""Report Italian IPA from the local eSpeak library in the Kokoro environment."""
import json
import os
import sys


def offline(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto"}:
        raise PermissionError("Rete disattivata")


def main():
    sys.addaudithook(offline)
    import espeakng_loader
    from phonemizer.backend import EspeakBackend
    from phonemizer.backend.espeak.wrapper import EspeakWrapper

    if sys.platform == "win32":
        from phonemizer.backend.espeak.api import EspeakAPI
        data_arg = EspeakAPI._data_path_argument
        EspeakAPI._data_path_argument = staticmethod(
            lambda *args: os.path.relpath(data_arg(*args).decode("utf-8")).encode("utf-8")
        )

    EspeakWrapper.set_library(espeakng_loader.get_library_path())
    EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
    words = json.load(sys.stdin)
    ipa = EspeakBackend("it", with_stress=True).phonemize(words)
    print(json.dumps([item.strip() for item in ipa]))


if __name__ == "__main__":
    main()
