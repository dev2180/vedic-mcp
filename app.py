"""Hugging Face Space entrypoint: the real code lives in the vedic_mcp package."""
# ZeroGPU Spaces refuse to start unless a @spaces.GPU function is registered.
# This app is CPU-only, so this no-op is never called and uses no GPU quota.
try:
    import spaces

    @spaces.GPU
    def _zerogpu_placeholder() -> int:
        return 0
except ImportError:  # running locally or on CPU hardware
    pass

from vedic_mcp.app import main

if __name__ == "__main__":
    main()
