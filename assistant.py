from __future__ import annotations
from signal_engine import generate_signal

def format_signal_text(s) -> str:
    return (
        f"XAUUSD {s.timeframe} signal\n"
        f"Bias: {s.bias}\n"
        f"Entry: {s.entry}\n"
        f"SL: {s.stop_loss}\n"
        f"TP1: {s.tp1}\n"
        f"TP2: {s.tp2}\n"
        f"TP3: {s.tp3}\n"
        f"Confidence: {s.confidence}/9\n"
        f"Note: {s.note}"
    )

def prediction_text(s) -> str:
    direction = "upward" if s.bias == "BUY" else "downward"
    return (
        "15-minute XAU update\n\n"
        f"Trend: {direction}\n"
        f"Current price: {s.entry}\n"
        f"Projected target: {s.projected_target}\n"
        f"Entry: {s.entry}\n"
        f"Stop loss: {s.stop_loss}\n"
        f"TP1: {s.tp1}\n"
        f"TP2: {s.tp2}\n"
        f"TP3: {s.tp3}\n"
        f"Confidence: {s.confidence}/9"
    )

def summary_text(preferred_timeframe: str = "30m") -> str:
    frames = ["1m", "5m", "15m", "30m", "1h", "4h"]
    sigs = [generate_signal(tf) for tf in frames]
    frame_bits = " | ".join(f"{s.timeframe}:{s.bias}({s.confidence})" for s in sigs)
    main_sig = generate_signal(preferred_timeframe)
    return "XAUUSD summary\n\n" + frame_bits + "\n\n" + format_signal_text(main_sig)

def screenshot_reply(caption: str) -> str:
    return (
        "Chart image received for XAUUSD.\n"
        "This starter version replies with text guidance only.\n"
        f"Caption: {caption or 'none'}"
    )
