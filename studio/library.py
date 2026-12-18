"""Registry + downloader for free high-quality sample libraries (SFZ) and amp models (NAM)."""
from __future__ import annotations

import io
import os
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB_DIR = Path(os.environ.get("AI_MUSIC_LIBRARIES", ROOT / "libraries"))

# Downloadable libraries (all free: CC0 / CC-BY).
LIBRARIES = {
    "salamander_piano": {"repo": "sfzinstruments/SalamanderGrandPiano", "mb": 714,
                         "license": "CC-BY 3.0, Alexander Holm", "desc": "Yamaha C5 grand piano, 16 velocity layers"},
    "jrhodes": {"repo": "sfzinstruments/jlearman.jRhodes3c", "mb": 17,
                "license": "see library readme, Jeff Learman", "desc": "1977 Rhodes Mark I electric piano"},
    "virtuosity_drums": {"repo": "sfzinstruments/virtuosity_drums", "mb": 1169,
                         "license": "CC0, Versilian Studios & Karoryfer", "desc": "Acoustic drum kit, multi-mic, round robins"},
    # Release zip: the repo's .gitattributes forces CRLF conversion, which corrupts WAVs in source archives.
    "black_green_guitars": {"repo": "sfzinstruments/karoryfer.black-and-green-guitars", "mb": 460,
                            "url": "https://github.com/sfzinstruments/karoryfer.black-and-green-guitars/releases/"
                                   "download/v1.000/Karoryfer_Black_And_Green_Guitars_1000.zip",
                            "license": "CC0, Karoryfer Samples", "desc": "Electric guitars recorded DI (for amp models)"},
    "black_blue_basses": {"repo": "sfzinstruments/karoryfer.black-and-blue-basses", "mb": 962,
                          "license": "CC0, Karoryfer Samples", "desc": "Electric basses recorded DI"},
    "vsco2": {"repo": "sgossner/VSCO-2-CE", "mb": 2280,
              "license": "CC0, Versilian Studios", "desc": "Orchestra: strings, brass, woodwinds, percussion"},
    "vcsl": {"repo": "sgossner/VCSL", "mb": 3880, "license": "CC0, Versilian Studios",
             "desc": "Versilian Community Sample Library: keys, organs, mallets, folk/world winds, world percussion"},
    "solo_sax": {"repo": "sfzinstruments/MTG.SoloSax", "mb": 99, "license": "CC-BY 4.0, Music Technology Group (UPF)",
                 "desc": "Soprano, alto, tenor and baritone saxophones"},
    "shiny_guitar": {"repo": "sfzinstruments/karoryfer.shinyguitar", "mb": 351,
                     "url": "https://github.com/sfzinstruments/karoryfer.shinyguitar/releases/download/v1.002/"
                            "Karoryfer.Shinyguitar.v1.002.zip",
                     "license": "CC0, Karoryfer Samples", "desc": "Archtop guitar, mic and magnetic pickup recorded"},
    "emily_guitar": {"repo": "sfzinstruments/karoryfer.emilyguitar", "mb": 98,
                     "url": "https://github.com/sfzinstruments/karoryfer.emilyguitar/releases/download/v1.001/"
                            "Karoryfer.Emilyguitar.v1.001.zip",
                     "license": "CC0, Karoryfer Samples", "desc": "Epiphone electric guitar, flatwound strings, DI"},
    "sneaky_bass": {"repo": "sfzinstruments/karoryfer.sneakybass", "mb": 324,
                    "url": "https://github.com/sfzinstruments/karoryfer.sneakybass/releases/download/v1.000/"
                           "Sneakybass_v1.000.zip",
                    "license": "CC0, Karoryfer Samples", "desc": "Late-night pizzicato double bass"},
    "naked_drums": {"repo": "sfzinstruments/WilkinsonAudio.NakedDrums", "mb": 1222,
                    "license": "CC-BY 4.0, Wilkinson Audio", "desc": "Naked Drums acoustic kit"},
    "swirly_drums": {"repo": "sfzinstruments/karoryfer.swirly-drums", "mb": 828,
                     "url": "https://github.com/sfzinstruments/karoryfer.swirly-drums/releases/download/v1.104/"
                            "Swirly.Drums_1104.zip",
                     "license": "CC0, Karoryfer Samples", "desc": "Swirly Drums acoustic kit"},
    "osiris_piano": {"repo": "sfzinstruments/Osiris_Piano", "mb": 437,
                     "url": "https://github.com/sfzinstruments/Osiris_Piano/releases/download/v0.925/Osiris_Piano_0925.zip",
                     "license": "CC0", "desc": "Osiris grand piano"},
    "erhu": {"repo": "sfzinstruments/aliexpress-erhu", "mb": 77,
             "url": "https://github.com/sfzinstruments/aliexpress-erhu/releases/download/v1.000/aliexpress-erhu_v1000.zip",
             "license": "CC0", "desc": "Chinese erhu (two-string fiddle)"},
    "cithara": {"repo": "sfzinstruments/cithara-barbarica", "mb": 168,
                "url": "https://github.com/sfzinstruments/cithara-barbarica/releases/download/v1.000/"
                       "cithara-barbarica_v1000.zip",
                "license": "CC0", "desc": "Cithara barbarica (lyre-like plucked instrument)"},
    "body_percussion": {"repo": "sfzinstruments/body_percussion", "mb": 37, "license": "CC0",
                        "desc": "Claps, snaps, stomps, body hits"},
}


def _vsco(folder, short=False, release=None, desc="", rng=""):
    return {"lib": "vsco2", "auto": [folder], "short": short, "release": release, "desc": desc, "range": rng}


def _vcsl(folder, short=False, release=None, desc="", rng="", fallback=0, shift=12):
    # VCSL names most samples one octave below the pitch they sound (checked by pitch detection), hence shift=12
    return {"lib": "vcsl", "auto": [folder], "short": short, "release": release, "desc": desc, "range": rng,
            "fallback": fallback, "shift": shift}


# GM number -> key in the Virtuosity kit (it has 2 toms and no china/clap)
VIRTUOSITY_MAP = {50: 48, 48: 48, 47: 50, 45: 41, 43: 43, 41: 41, 52: 55, 39: 40}
# Naked Drums: 5 toms (48 47 45 43 41), open hat on 49, crashes on 55/57, chinas on 50/52, splashes on 54/56
NAKED_MAP = {46: 49, 49: 55, 52: 50, 55: 54, 50: 48, 48: 47, 47: 45, 45: 43, 43: 41, 39: 40, 59: 51}
# Swirly Drums basic kit: 3 toms (47 45 41), one crash (49); open hat moved to its own key 46 by the patch below
SWIRLY_MAP = {50: 47, 48: 47, 47: 45, 43: 41, 52: 49, 55: 49, 57: 49, 53: 51, 59: 51, 37: 40, 39: 40}
# The kit picks hi-hat openness from a pedal CC (0 = closed); give each openness its own key instead.
SWIRLY_PATCH = {'#include "keymaps/keymap_basic.sfz"': '#include "keymaps/keymap_basic.sfz"\n'
                '#define $HTCLOSEKEY 85\n#define $HTLOOSEKEY 86\n#define $HTQTRKEY 87\n#define $HTHALFKEY 88\n'
                '#define $HTOPENKEY 46\n#define $HTCLOSELO 0\n#define $HTLOOSELO 0\n#define $HTQTRLO 0\n'
                '#define $HTHALFLO 0\n#define $HTOPENLO 0\n#define $HTCLOSEHI 127\n#define $HTLOOSEHI 127\n'
                '#define $HTQTRHI 127\n#define $HTHALFHI 127\n'}
# Body percussion: stomps for kicks, claps for snares, snaps for hats, chest/belly/thigh slaps for toms
BODY_MAP = {36: 40, 35: 41, 38: 61, 40: 60, 39: 61, 37: 56, 42: 56, 44: 58, 46: 57, 54: 57, 41: 46, 43: 47,
            45: 44, 47: 42, 48: 49, 50: 52, 49: 61, 51: 57}
_SI, _SM = "Idiophones/Struck Idiophones/", "Membranophones/Struck Membranophones/"
# World hand percussion from VCSL, on General MIDI drum keys
HAND_PERC_KIT = {
    36: [_SI + "Cajon/Cajon_hit1_*"], 38: [_SI + "Cajon/Cajon_hit2_*"], 40: [_SI + "Cajon/Cajon_hit3_*"],
    39: [_SI + "Claps/Clap_*"], 37: [_SI + "Claves/Claves1_Hit_*"],
    42: [_SI + "Shaker, Small/Mid_ShakerHighFaster_Down*"], 44: [_SI + "Shaker, Small/Mid_ShakerLowFaster_Up*"],
    46: [_SI + "Tambourine 1/Tamb1_Shake_*"], 54: [_SI + "Tambourine 1/Tamb1_Hit_*"],
    70: [_SI + "Shaker, Small/Mid_ShakerDouble_Down*"],
    41: [_SM + "Frame Drum/HDrumL_Hit_*"], 43: [_SM + "Frame Drum/HDrumS_Hit_*"],
    45: [_SM + "Darbuka/Darbuka_1_hit_*"], 47: [_SM + "Darbuka/Darbuka_2_hit_*"],
    48: [_SM + "Darbuka/Darbuka_3_hit_*"], 50: [_SM + "Darbuka/Darbuka_4_hit_*"],
    60: [_SM + "Bongos/BongoH_Hit1_*"], 61: [_SM + "Bongos/BongoL_Hit1_*"],
    62: [_SM + "Conga/Quinto_HitN_*"], 63: [_SM + "Conga/Conga_HitFM_*"], 64: [_SM + "Conga/Tumba_HitN_*"],
    56: [_SI + "Cowbells/Cowbell1_Normal_*"], 67: [_SI + "Agogo Bells/Agogo_High_*"],
    68: [_SI + "Agogo Bells/Agogo_Low_*"], 75: [_SI + "Claves/Claves2_Hit_*"],
    76: [_SI + "Slit Drum/LogDrumHi_*"], 77: [_SI + "Slit Drum/LogDrumLo_*"],
    81: [_SI + "Triangles/Triangle1_Hit_*"], 80: [_SI + "Triangles/Triangle1_HitM_*"],
    49: [_SI + "Finger Cymbals/*"],
}

# Instruments the AI can use as "instrument": "sfz:<name>".
INSTRUMENTS = {
    # --- keys
    "grand_piano": {"lib": "salamander_piano", "sfz": "Salamander Grand Piano V3.sfz", "fallback": 0,
                    "desc": "Yamaha C5 concert grand, 16 velocity layers", "range": "A0-C8"},
    "rhodes": {"lib": "jrhodes", "sfz": "jRhodes3c-looped-flac-sfz/_jRhodes-stereo-looped.sfz", "fallback": 4,
               "desc": "1977 Rhodes Mark I electric piano (neo-soul, lo-fi, hip-hop)", "range": "E1-G7"},
    "upright_piano": {**_vsco("Keys/Upright Nr1", desc="Upright piano, intimate/lo-fi", rng="C1-C8"), "fallback": 0},
    # --- drums (use drum names/patterns like the GM kits)
    "acoustic_drums": {"lib": "virtuosity_drums", "sfz": "Programs/01-basic-kit.sfz", "drums": True,
                       "drum_map": VIRTUOSITY_MAP, "fallback_kit": "Room",
                       "desc": "Real acoustic kit (rock, metal, pop, jazz): 2 toms, crash, ride, hats"},
    "acoustic_drums_full": {"lib": "virtuosity_drums", "sfz": "Programs/02-full-kit.sfz", "drums": True,
                            "drum_map": VIRTUOSITY_MAP, "fallback_kit": "Room",
                            "desc": "Same kit, all microphones (bigger, roomier)"},
    "808_kit": {"generated": True, "drums": True, "fallback_kit": "808/909", "desc": "Roland TR-808 style (hip-hop, trap, R&B)"},
    "909_kit": {"generated": True, "drums": True, "fallback_kit": "808/909", "desc": "Roland TR-909 style (house, techno, EDM)"},
    "trap_kit": {"generated": True, "drums": True, "fallback_kit": "808/909", "desc": "Trap: boomy kick, clap-snare, tight hats"},
    # --- electric guitars: recorded DI, played through an amp model ("amp")
    "electric_guitar": {"lib": "black_green_guitars", "sfz": "Programs/04-green_twang.sfz", "amp": "rock", "fallback": 27,
                        "desc": "Gretsch electric, DI + amp model. Sustained notes/chords", "range": "E2-E6"},
    "electric_guitar_2": {"lib": "black_green_guitars", "sfz": "Programs/07-black_twang.sfz", "amp": "rock", "fallback": 27,
                          "desc": "Hofner Club electric (darker), DI + amp model", "range": "E2-E6"},
    "electric_guitar_mute": {"lib": "black_green_guitars", "sfz": "Programs/05-green_staccato.sfz", "amp": "metal",
                             "palm_mute": True, "fallback": 28,
                             "desc": "Short/palm-muted picking for chugs and riffs", "range": "E2-E6"},
    # --- basses
    "bass_guitar": {"lib": "black_blue_basses", "sfz": "Programs/05-darkblack_pluck.sfz", "amp": "bass_clean", "fallback": 33,
                    "desc": "Electric bass, fingerstyle DI", "range": "E1-G4"},
    "bass_guitar_warm": {"lib": "black_blue_basses", "sfz": "Programs/06-darkblack_pluck_warm.sfz", "amp": "bass_clean",
                         "fallback": 33, "desc": "Electric bass, warmer tone", "range": "E1-G4"},
    "bass_guitar_mute": {"lib": "black_blue_basses", "sfz": "Programs/09-darkblack_stac.sfz", "amp": "bass_grit",
                         "fallback": 34, "desc": "Short/staccato bass for tight riffs", "range": "E1-G4"},
    # --- orchestra (VSCO 2)
    "violins": _vsco("Strings/Violin Section/susVib", desc="Violin section, sustained vibrato", rng="G3-A7"),
    "violins_pizz": _vsco("Strings/Violin Section/Pizz", True, desc="Violin section pizzicato", rng="G3-A7"),
    "violins_spic": _vsco("Strings/Violin Section/Spic", True, desc="Violin section spiccato (short)", rng="G3-A7"),
    "violins_trem": _vsco("Strings/Violin Section/Trem", desc="Violin section tremolo", rng="G3-A7"),
    "violin_solo": _vsco("Strings/Solo Violin/Arco Vib", desc="Solo violin, expressive", rng="G3-C7"),
    "violas": _vsco("Strings/Viola Section/susvib", desc="Viola section, sustained", rng="C3-E6"),
    "violas_pizz": _vsco("Strings/Viola Section/pizz", True, desc="Viola pizzicato", rng="C3-E6"),
    "violas_spic": _vsco("Strings/Viola Section/spic", True, desc="Viola spiccato", rng="C3-E6"),
    "violas_trem": _vsco("Strings/Viola Section/trem", desc="Viola tremolo", rng="C3-E6"),
    "cellos": _vsco("Strings/Cello Section/susvib", desc="Cello section, sustained", rng="C2-A5"),
    "cellos_pizz": _vsco("Strings/Cello Section/pizzT", True, desc="Cello pizzicato", rng="C2-A5"),
    "cellos_spic": _vsco("Strings/Cello Section/spic", True, desc="Cello spiccato", rng="C2-A5"),
    "cellos_trem": _vsco("Strings/Cello Section/trem", desc="Cello tremolo", rng="C2-A5"),
    "contrabass": _vsco("Strings/Solo Contrabass/SusVib", desc="Double bass, sustained", rng="E1-G3"),
    "contrabass_pizz": _vsco("Strings/Solo Contrabass/Pizz", True, desc="Double bass pizzicato", rng="E1-G3"),
    "contrabass_spic": _vsco("Strings/Solo Contrabass/Spic", True, desc="Double bass spiccato", rng="E1-G3"),
    "harp": _vsco("Strings/Harp", True, 1.2, desc="Concert harp", rng="C1-G7"),
    "french_horn": _vsco("Brass/F Horn/sus", desc="French horn, sustained", rng="B1-F5"),
    "french_horn_stac": _vsco("Brass/F Horn/stac", True, desc="French horn staccato", rng="B1-F5"),
    "french_horn_mute": _vsco("Brass/F Horn/mute", desc="Muted French horn", rng="B1-F5"),
    "trumpet": _vsco("Brass/Trumpet/sus", desc="Trumpet, sustained", rng="F#3-D6"),
    "trumpet_vib": _vsco("Brass/Trumpet/susvib", desc="Trumpet with vibrato", rng="F#3-D6"),
    "trumpet_stac": _vsco("Brass/Trumpet/stac", True, desc="Trumpet staccato", rng="F#3-D6"),
    "trombone": _vsco("Brass/Tenor Trombone/sus", desc="Tenor trombone, sustained", rng="E2-F5"),
    "trombone_stac": _vsco("Brass/Tenor Trombone/stac", True, desc="Trombone staccato", rng="E2-F5"),
    "tuba": _vsco("Brass/Tuba/sus", desc="Tuba, sustained", rng="D1-F4"),
    "tuba_stac": _vsco("Brass/Tuba/stac", True, desc="Tuba staccato", rng="D1-F4"),
    "flute": _vsco("Woodwinds/Flute/susvib", desc="Flute with vibrato", rng="C4-C7"),
    "flute_stac": _vsco("Woodwinds/Flute/stac", True, desc="Flute staccato", rng="C4-C7"),
    "oboe": _vsco("Woodwinds/Oboe/Vib", desc="Oboe", rng="Bb3-A6"),
    "oboe_stac": _vsco("Woodwinds/Oboe/Stacc", True, desc="Oboe staccato", rng="Bb3-A6"),
    "clarinet": _vsco("Woodwinds/Clarinet/susLong", desc="Clarinet", rng="D3-Bb6"),
    "clarinet_stac": _vsco("Woodwinds/Clarinet/stac", True, desc="Clarinet staccato", rng="D3-Bb6"),
    "bassoon": _vsco("Woodwinds/Bassoon/sus", desc="Bassoon", rng="Bb1-E5"),
    "bassoon_stac": _vsco("Woodwinds/Bassoon/stac", True, desc="Bassoon staccato", rng="Bb1-E5"),
    "piccolo": _vsco("Woodwinds/Piccolo/Sus", desc="Piccolo", rng="D5-C8"),
    "glockenspiel": _vsco("Percussion/Glock", True, 1.5, desc="Glockenspiel", rng="G5-C8"),
    "marimba": _vsco("Percussion/Marimba", True, 0.8, desc="Marimba", rng="C2-C7"),
    "xylophone": _vsco("Percussion/Xylo", True, 0.6, desc="Xylophone", rng="F3-C8"),
    # --- more keys
    "osiris_piano": {"lib": "osiris_piano", "sfz": "Programs/01-natural.sfz", "fallback": 0, "range": "A0-C8",
                     "desc": "Osiris grand piano, natural tone: softer, rounder colour than grand_piano"},
    "steinway_piano": _vcsl("Chordophones/Zithers/Grand Piano, Steinway B/Sus", rng="A0-C8", fallback=0, shift=0,
                            desc="Steinway B grand, close-miked: bright, detailed (pop ballads, film)"),
    "harpsichord": _vcsl("Chordophones/Zithers/Harpsichord, French/Sustains", release=0.25, rng="D1-C6", fallback=6,
                         desc="French harpsichord (baroque, medieval courts, fantasy taverns, period drama)"),
    "pipe_organ": _vcsl("Aerophones/Edge-blown Aerophones/Pipe Organ/Loud", release=0.8, rng="C2-C7", fallback=19,
                        desc="Church pipe organ, full and loud with deep 16' bass (cathedrals, gothic, epic climaxes)"),
    "pipe_organ_soft": _vcsl("Aerophones/Edge-blown Aerophones/Pipe Organ/Quiet", release=0.8, rng="C2-C7",
                             fallback=19, desc="Church pipe organ, soft flute stops (hymns, reflective pads, gentle drones)"),
    "chamber_organ": _vcsl("Aerophones/Edge-blown Aerophones/Renaissance Organ/8'", release=0.4, rng="C2-E6",
                           fallback=20, desc="Small renaissance chamber organ, breathy (folk, medieval, chapel)"),
    # --- mallets & bells
    "vibraphone": _vcsl("Idiophones/Struck Idiophones/Vibraphone/Soft Mallets", True, 1.5, rng="F3-F6",
                        fallback=11, desc="Vibraphone, soft mallets (jazz, lo-fi, dreamy pop)"),
    "tubular_bells": _vcsl("Idiophones/Struck Idiophones/Tubular Bells 1", True, 2.0, rng="C4-F5", fallback=14,
                           desc="Tubular bells / chimes (church bells, weddings, dramatic hits)"),
    # Hand chimes recorded softly; by ear they read as a music box (earshot: "a music box" z +3.8)
    "music_box": _vcsl("Idiophones/Struck Idiophones/Hand Chimes", True, 2.0, rng="C4-C7", fallback=10,
                       desc="Music-box / celesta-like bells (lullabies, magic, toy and dream scenes, Christmas)"),
    "kalimba": _vcsl("Idiophones/Plucked Idiophones/Kalimba, Tanzania", True, 1.0, rng="G2-C#7", fallback=108,
                     desc="Kalimba / mbira thumb piano (lo-fi, chill, African, cute game music)"),
    "balafon": _vcsl("Idiophones/Struck Idiophones/Balafon/Soft Mallet", True, 0.8, rng="C#4-F6", fallback=12,
                     desc="Balafon, West African wooden xylophone (world, tribal, jungle levels)"),
    # --- folk & world
    "harmonica": _vcsl("Aerophones/Free Aerophones/Harmonica-Hohner-Special20-C/Sustains/Normal", rng="C4-C7",
                       fallback=22, desc="Blues harmonica in C (blues, country, folk, western)"),
    "recorder": _vcsl("Aerophones/Edge-blown Aerophones/Baroque Alto Recorder/Sustain", rng="F4-E6", fallback=74,
                      desc="Baroque alto recorder (medieval, renaissance, village/shire themes)"),
    "ocarina": _vcsl("Aerophones/Edge-blown Aerophones/Ocarina, Typical/Sustains/Sus", rng="A4-C#6", fallback=79,
                     desc="Ocarina (fantasy adventure, Zelda-like, pastoral)"),
    "folk_harp": _vcsl("Chordophones/Composite Chordophones/Folk Harp", True, 1.2, rng="C2-G#6", fallback=46,
                       desc="Celtic folk harp, warm and intimate (fantasy, Celtic, lullabies)"),
    "psaltery": _vcsl("Chordophones/Zithers/Psaltery, Bowed and Plucked/Pluck", True, 1.0, rng="A#4-F#6",
                      fallback=15, desc="Plucked psaltery, bright medieval zither (fantasy, early music)"),
    "bowed_psaltery": _vcsl("Chordophones/Zithers/Psaltery, Bowed and Plucked/LongBow", release=0.6, rng="A#4-F#6",
                            fallback=49, desc="Bowed psaltery, eerie glass-harp-like sustain (dark fantasy, mystery, ghosts)"),
    "dan_tranh": _vcsl("Chordophones/Zithers/Dan Tranh/Normal", True, 1.0, rng="B2-B5", fallback=107,
                       desc="Dan tranh, Vietnamese zither like a koto/guzheng (East Asian, serene)"),
    "strumstick": _vcsl("Chordophones/Composite Chordophones/Strumstick/Finger", True, 1.0, rng="D3-A5", fallback=25,
                        desc="Strumstick, fingerpicked folk dulcimer-like lute (folk, bard songs, campfire)"),
    "erhu": {"lib": "erhu", "sfz": "Programs/02-erhu_long.sfz", "fallback": 110, "range": "D4-A5",
             "key_offset": -12, "bend_range": 12,  # sounds an octave above the key
             "desc": "Erhu, Chinese two-string fiddle (East Asian, wuxia, sorrowful leads)"},
    "cithara": {"lib": "cithara", "sfz": "Programs/02-cithara_barbarica_finger.sfz", "fallback": 46, "range": "E4-C6",
                "key_offset": -12, "bend_range": 12,  # sounds an octave above the key
                "desc": "Cithara barbarica, ancient lyre played with fingers (fantasy, ancient Greece/Rome, bards)"},
    # --- acoustic & more electric guitars
    "acoustic_guitar": {"lib": "shiny_guitar", "sfz": "Programs/main.sfz", "fallback": 25, "range": "E2-E6",
                        "patch": {"$sample_dir/": "../Samples/", "set_cc100=0": "set_cc100=127"},
                        "desc": "Archtop guitar, microphone (acoustic): jazz, folk, singer-songwriter"},
    "jazz_guitar": {"lib": "shiny_guitar", "sfz": "Programs/main.sfz", "amp": "clean", "fallback": 26,
                    "range": "E2-E6", "patch": {"$sample_dir/": "../Samples/"},
                    "desc": "Archtop guitar, pickup DI + clean amp (jazz, soul, smooth chords)"},
    "electric_guitar_3": {"lib": "emily_guitar", "sfz": "emily_basic.sfz", "amp": "indie", "fallback": 27,
                          "range": "E2-E6",
                          "desc": "Epiphone electric, flatwound strings, DI + amp (indie, surf, garage, punk)"},
    # --- more basses
    "upright_bass": {"lib": "sneaky_bass", "sfz": "Programs/02-sneakybass_pluck.sfz", "fallback": 32, "bend_range": 12,
                     "key_offset": 12,  # mapped at written pitch; a double bass sounds an octave lower
                     "range": "C1-C4", "desc": "Upright double bass, plucked (late-night jazz, swing, noir, lo-fi)"},
    # --- saxophones
    "soprano_sax": {"lib": "solo_sax", "sfz": "MTG Solo Saxophones/MTG Soprano Sax.sfz", "fallback": 64,
                    "range": "G#3-E6", "desc": "Soprano saxophone (smooth jazz, bright melodies)"},
    "alto_sax": {"lib": "solo_sax", "sfz": "MTG Solo Saxophones/MTG Alto Sax.sfz", "fallback": 65,
                 "range": "C#3-A5", "desc": "Alto saxophone (jazz, funk, pop and R&B solos)"},
    "tenor_sax": {"lib": "solo_sax", "sfz": "MTG Solo Saxophones/MTG Tenor Sax.sfz", "fallback": 66,
                  "range": "G#2-E5", "desc": "Tenor saxophone (jazz, soul, rock'n'roll, noir)"},
    "baritone_sax": {"lib": "solo_sax", "sfz": "MTG Solo Saxophones/MTG Baritone Sax.sfz", "fallback": 67,
                     "range": "C2-A4", "desc": "Baritone saxophone (funk riffs, horn-section bottom, ska)"},
    # --- more drum kits & percussion
    "naked_drums": {"lib": "naked_drums", "sfz": "Wilkinson Audio/Naked Drums/Stereo/Naked Drums OH.sfz",
                    "drums": True, "drum_map": NAKED_MAP, "fallback_kit": "Room",
                    "desc": "Second acoustic kit, punchy studio sound (pop, rock, indie): 5 toms, 2 crashes, china"},
    "swirly_drums": {"lib": "swirly_drums", "sfz": "Programs/Basic_kit.sfz", "drums": True, "drum_map": SWIRLY_MAP,
                     "patch": SWIRLY_PATCH, "fallback_kit": "Room",
                     "desc": "Third acoustic kit, vintage roomy and loose (funk, soul, indie, jazz): 3 toms"},
    "hand_percussion": {"lib": "vcsl", "kit_map": HAND_PERC_KIT, "drums": True, "fallback_kit": 0,
                        "desc": "World hand percussion: cajon (kick/snare), darbuka & frame drums (toms), bongos, "
                                "congas, shakers (hats), tambourine, cowbell, agogo, claves, log drum, triangle"},
    "body_percussion": {"lib": "body_percussion", "sfz": "Programs/body.sfz", "drums": True, "drum_map": BODY_MAP,
                        "fallback_kit": 0,
                        "desc": "Body percussion: stomps (kick), claps (snare), finger snaps (hats), chest/thigh slaps"},
}
# GM fallbacks for orchestra instruments if VSCO isn't installed
_ORCH_FALLBACK = {"violin": 40, "viola": 41, "cello": 42, "contrabass": 43, "harp": 46, "french_horn": 60,
                  "trumpet": 56, "trombone": 57, "tuba": 58, "flute": 73, "oboe": 68, "clarinet": 71, "bassoon": 70,
                  "piccolo": 72, "glockenspiel": 9, "marimba": 12, "xylophone": 13}
for _n, _i in INSTRUMENTS.items():
    if "fallback" not in _i and "fallback_kit" not in _i:
        _i["fallback"] = next((v for k, v in _ORCH_FALLBACK.items() if _n.startswith(k)), 48)
        if _n.endswith("_pizz"):
            _i["fallback"] = 45


def resolve(name: str) -> dict:
    """Instrument name (or path to a .sfz file) -> render info. Falls back to GM if a library is missing."""
    from . import automap, drumsynth
    if name not in INSTRUMENTS:
        p = Path(name)
        if p.suffix.lower() == ".sfz" and p.exists():
            return {"sfz": str(p.resolve()), "label": f"SFZ {p.name}"}
        raise ValueError(f"Unknown sfz instrument {name!r}. Available: {sorted(INSTRUMENTS)} (or a path to a .sfz)")
    info = dict(INSTRUMENTS[name])
    info["label"] = f"{name} ({info.get('desc', '')})"
    if info.get("generated"):
        info["sfz"] = str(drumsynth.ensure_kits()[name])
        return info
    lib = info["lib"]
    if not is_installed(lib):
        info["missing"] = lib
        return info
    root = lib_path(lib)
    if "auto" in info:
        sfz = root / f"_auto_{name}.sfz"
        if not sfz.exists():
            sfz.write_text(automap.build_sfz([root / f for f in info["auto"]], root, short=info.get("short", False),
                                             release=info.get("release"), shift=info.get("shift", 0)),
                           encoding="utf-8")
        info["sfz"] = str(sfz)
    elif "kit_map" in info:  # unpitched kit assembled from loose samples: {midi key: [globs]}
        sfz = root / f"_kit_{name}.sfz"
        if not sfz.exists():
            sfz.write_text(automap.build_kit(info["kit_map"], root), encoding="utf-8")
        info["sfz"] = str(sfz)
    elif "patch" in info:
        # Copy of a library program with text replacements (e.g. default CC values), written next to the
        # original so its relative #include and sample paths still work.
        src = root / info["sfz"]
        sfz = src.parent / f"_patched_{name}.sfz"
        text = src.read_text(encoding="utf-8", errors="replace")
        for inc in info.get("inline", []):  # pull an #include'd file in so the patch can edit it too
            body = (src.parent / inc).read_text(encoding="utf-8", errors="replace")
            text = text.replace(f'#include "{inc}"', body)
        for old, new in info["patch"].items():
            text = text.replace(old, new)
        if not sfz.exists() or sfz.read_text(encoding="utf-8", errors="replace") != text:
            sfz.write_text(text, encoding="utf-8")
        info["sfz"] = str(sfz)
    else:
        info["sfz"] = str(root / info["sfz"])
    return info


def lib_path(name: str) -> Path:
    return LIB_DIR / name


def is_installed(name: str) -> bool:
    return (lib_path(name) / ".installed").exists()


def download(name: str, log=print) -> Path:
    info = LIBRARIES[name]
    dest = lib_path(name)
    if is_installed(name):
        log(f"{name}: already installed")
        return dest
    url = info.get("url") or f"https://github.com/{info['repo']}/archive/HEAD.zip"
    LIB_DIR.mkdir(parents=True, exist_ok=True)
    tmp = LIB_DIR / f"{name}.zip.part"
    log(f"{name}: downloading ~{info['mb']} MB from {url}")
    with urllib.request.urlopen(url) as resp, open(tmp, "wb") as f:
        done = 0
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if done % (100 << 20) < (1 << 20):
                log(f"{name}: {done >> 20} MB")
    log(f"{name}: extracting")
    if dest.exists():
        shutil.rmtree(dest)
    staging = LIB_DIR / f"{name}.extract"
    with zipfile.ZipFile(tmp) as z:
        z.extractall(staging)
    entries = list(staging.iterdir())
    # Source archives wrap everything in one top folder; release zips may not.
    src = entries[0] if len(entries) == 1 and entries[0].is_dir() else staging
    shutil.move(str(src), str(dest))
    shutil.rmtree(staging, ignore_errors=True)
    tmp.unlink()
    (dest / ".installed").write_text(info["repo"], encoding="utf-8")
    log(f"{name}: installed at {dest}")
    return dest


CALIBRATION_FILE = LIB_DIR / "calibration.json"
TARGET_RMS_DB = -28.0


def calibration_gain_db(name: str, info: dict) -> float:
    """Gain that brings an instrument to a common reference loudness (measured once, cached)."""
    import json

    import numpy as np

    from .sfz import render_sfz
    from .theory import note_to_midi

    key = f"{name}|{info['sfz']}"
    cache = json.loads(CALIBRATION_FILE.read_text(encoding="utf-8")) if CALIBRATION_FILE.exists() else {}
    if key in cache:
        return cache[key]
    sr = 44100
    if info.get("drums"):
        keys = [36, 38, 42, 42, 36, 38, 46, 42]
    else:
        lo, hi = (note_to_midi(x) for x in info.get("range", "C3-C6").split("-"))
        mid = (lo + hi) // 2
        keys = [max(lo, mid - 12), mid - 5, mid, min(hi, mid + 4)]
    ev = []
    for i, k in enumerate(keys):
        k = (info.get("drum_map") or {}).get(k, k) + int(info.get("key_offset", 0))
        ev += [(int(i * 0.5 * sr), "on", k, 100), (int((i * 0.5 + 0.45) * sr), "off", k, 0)]
    audio = render_sfz(info["sfz"], ev, int(sr * (len(keys) * 0.5 + 0.5)), sr)
    rms_db = 20 * np.log10(float(np.sqrt(np.mean(audio ** 2))) + 1e-9)
    gain = round(max(-12.0, min(30.0, TARGET_RMS_DB - rms_db)), 1)
    cache[key] = gain
    CALIBRATION_FILE.parent.mkdir(parents=True, exist_ok=True)
    CALIBRATION_FILE.write_text(json.dumps(cache, indent=1), encoding="utf-8")
    return gain


NAM_REPO = "https://raw.githubusercontent.com/pelennor2170/NAM_models/main/"
IR_REPO = "https://media.githubusercontent.com/media/fnpngn/IR/master/"
IR_SOURCES = {
    "mesa_4x12_v30.wav": "0Miscellaneous/ML Sound Lab's BEST IR IN THE WORLD.wav",
    "v30_sm57.wav": "0Miscellaneous/SMG_UK_V30 57_dc.wav",
    "marshall_1960a.wav": "1960a/1960a Audix i5/4x12-i5-1in-1.5c.wav",
    "modern_metal_chugslayer.wav": "Free Impulse Responses_Modern Metal Songwriter/IR's/Chugslayer.wav",
    "bass_ampeg_svt_810.wav": "Bass IR Shiftline/07_Ampeg_SVT-810E_by_Shift_Line.wav",
    "bass_balanced.wav": "FREE BASS IR Pack - Modern Music Solutions/BALANCED.wav",
}
SFIZZ_URL = "https://github.com/sfztools/sfizz/releases/download/1.2.3/sfizz-1.2.3-win64.zip"


def download_amps(log=print) -> None:
    """Neural Amp Modeler captures (community, free) + cabinet impulse responses (free packs)."""
    import urllib.parse
    from .amp import AMPS, IR_DIR, NAM_DIR
    NAM_DIR.mkdir(parents=True, exist_ok=True)
    IR_DIR.mkdir(parents=True, exist_ok=True)
    for file, _ in AMPS.values():
        if not (NAM_DIR / file).exists():
            log(f"amp model: {file}")
            urllib.request.urlretrieve(NAM_REPO + urllib.parse.quote(file), NAM_DIR / file)
    for file, src in IR_SOURCES.items():
        if not (IR_DIR / file).exists():
            log(f"cabinet IR: {file}")
            urllib.request.urlretrieve(IR_REPO + urllib.parse.quote(src), IR_DIR / file)


def download_sfizz(log=print) -> None:
    from .sfz import DLL_PATH
    if DLL_PATH.exists():
        return
    engines = ROOT / "engines"
    engines.mkdir(exist_ok=True)
    log("sfizz: downloading")
    with urllib.request.urlopen(SFIZZ_URL) as resp:
        data = resp.read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(engines / "sfizz")


def status() -> dict:
    return {n: {"installed": is_installed(n), "size_mb": i["mb"], "license": i["license"], "desc": i["desc"]}
            for n, i in LIBRARIES.items()}


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or "engines" in args:
        download_sfizz()
        download_amps()
    for n in [a for a in args if a != "engines"] or ([] if args else list(LIBRARIES)):
        download(n)
