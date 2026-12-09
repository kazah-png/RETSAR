#pragma once
#include "physical_input_router.hpp"
#include <cstdint>

namespace retsar::lab::input {
// Pure, allocation-free decoders from raw keyboard/mouse wire formats to the
// portable Event model used by physical_input_router.hpp. These are byte-level
// transforms only: they do not read Windows input, install hooks, talk to a
// driver or reach the host input stack. A real filter adapter (kmdf_passthrough)
// feeds equivalent bytes later and must keep unsupported input on a safe
// pass-through path.
//
// Keyboard: PS/2 scan-code set 2 sequences. 0xE0/0xE1 are extend-prefixes, 0xF0
// marks a make followed by a break (release). The scanner is one byte at a time;
// it reports only complete make/break transitions and otherwise consumes partial
// prefixes or the break marker silently.
//
// Mouse: classic 3-byte relative packet. Byte0 holds buttons and sign/overflow
// bits; byte1 is delta-x; byte2 is delta-y. A bare 3-byte packet cannot express
// "button released" (buttons==0 is also "no button moving"), so the decoder is
// stateful: it emits an explicit Button up when a previously-pressed button turns
// off. This is required so physical_input_router.hpp can release its held owner.

enum class DecodeResult : std::uint8_t {
    NeedMore, MadeKey, BrokeKey, ButtonDown, ButtonUp, Motion, Invalid
};

inline DecodeResult DecodeKey(const std::uint8_t* data, std::size_t size,
                              std::size_t& pos, Event& out) noexcept {
    if (pos >= size) return DecodeResult::NeedMore;
    std::uint16_t bank = 0;
    while (pos < size && (data[pos] == 0xE0 || data[pos] == 0xE1)) {
        const std::uint16_t b = std::uint16_t(data[pos] << 8);
        bank = bank ? bank : b;
        ++pos;
        if (pos < size && data[pos] == 0xE1) { bank = 0xE100; ++pos; break; }
    }
    if (pos >= size) return DecodeResult::NeedMore;
    const bool isBreak = data[pos] == 0xF0;
    if (isBreak) {
        ++pos;
        if (pos >= size) return DecodeResult::NeedMore;
    }
    const std::uint8_t scan = data[pos++];
    if (scan == 0xE0 || scan == 0xE1 || scan == 0xF0) { --pos; return DecodeResult::NeedMore; }
    out = Event{ Kind::Key, std::uint16_t(bank | scan), !isBreak, 0, 0 };
    return isBreak ? DecodeResult::BrokeKey : DecodeResult::MadeKey;
}

class MouseDecoder {
public:
    // Feed a 3-byte relative packet at data[pos..]. Emits at most one button
    // transition first, then a motion delta. Returns NeedMore when the packet is
    // incomplete and Invalid on an overflow/ambiguous packet.
    DecodeResult Step(const std::uint8_t* data, std::size_t size,
                      std::size_t& pos, Event& out) noexcept {
        if (pos + 3 > size) return DecodeResult::NeedMore;
        const std::uint8_t b0 = data[pos];
        const uint8_t pressed = static_cast<uint8_t>(b0 & 0x07);
        const uint8_t changed = static_cast<uint8_t>(pressed ^ last_);
        if (changed != 0) {
            // Emit the lowest changed button transition, then consume the packet.
            const int bit = LowestSetBit(changed);
            out = Event{ Kind::Button, ButtonCode(static_cast<uint8_t>(1u << bit)),
                         static_cast<bool>((pressed >> bit) & 1), 0, 0 };
            last_ = pressed;
            pos += 3;
            return static_cast<bool>((pressed >> bit) & 1)
                ? DecodeResult::ButtonDown : DecodeResult::ButtonUp;
        }
        const bool xOvfl = (b0 >> 6) & 1, yOvfl = (b0 >> 7) & 1;
        if (xOvfl || yOvfl) { pos += 3; return DecodeResult::Invalid; }
        out = Event{ Kind::Motion, 0, false,
                     static_cast<std::int8_t>(data[pos + 1]),
                     static_cast<std::int8_t>(data[pos + 2]) };
        pos += 3;
        return DecodeResult::Motion;
    }
private:
    static uint16_t ButtonCode(uint8_t bitmask) noexcept {
        switch (bitmask) {
        case 0x01: return 1; // left
        case 0x02: return 2; // right
        case 0x04: return 4; // middle
        default: return 0;
        }
    }
    static int LowestSetBit(uint8_t v) noexcept { int i = 0; while (i < 8 && !((v >> i) & 1)) ++i; return i; }
    uint8_t last_ = 0;
};
} // namespace retsar::lab::input
