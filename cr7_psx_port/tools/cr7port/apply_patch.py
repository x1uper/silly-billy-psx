#!/usr/bin/env python3
"""
apply_patch.py - Wires the CR7 (SIU) week into an existing PSXFunkin tree.
Run from the repo root. Safe to run twice (it skips edits already applied).
"""
import sys

def edit(path, fn):
    s = open(path, 'rb').read().decode('utf-8')
    crlf = '\r\n' in s
    new = fn(s.replace('\r\n', '\n'))
    open(path, 'wb').write((new.replace('\n', '\r\n') if crlf else new).encode('utf-8'))

def rep(s, old, new, tag):
    if new in s:
        return s                      # already applied
    if old not in s:
        sys.exit("apply_patch: could not find the anchor for %s" % tag)
    return s.replace(old, new, 1)

def stage_h(s):
    s = rep(s, "\tStageId_2_4, //Clucked\n", "\tStageId_2_4, //Clucked\n\t\n\tStageId_Cr7_1, //CR7 (SIU)\n", "stage.h enum")
    s = rep(s, "\tu8 note_swap;\n", "\tu8 note_swap;\n\tboolean hide_hud; //Hide score, health bar and icons (set by stage overlays)\n", "stage.h hide_hud")
    return s

def stage_c(s):
    s = rep(s, "\tstage.state = StageState_Play;\n", "\tstage.state = StageState_Play;\n\tstage.hide_hud = false;\n", "stage.c reset")
    s = rep(s, "\t\t\t//Draw score\n\t\t\tfor (int i = 0; i < ((stage.mode >= StageMode_2P) ? 2 : 1); i++)",
               "\t\t\t//Draw score\n\t\t\tfor (int i = 0; i < ((stage.mode >= StageMode_2P) ? 2 : 1) && !stage.hide_hud; i++)", "stage.c score")
    s = rep(s, "\t\t\t\t//Draw health heads\n", "\t\t\t\t//Draw health heads\n\t\t\t\tif (!stage.hide_hud)\n\t\t\t\t{\n", "stage.c health open")
    c = "\t\t\t\tStage_DrawTex(&stage.tex_hud1, &health_back, &health_dst, stage.bump);\n"
    if "\t\t\t\t}\n\t\t\t}\n\t\t\t\n\t\t\t//Draw stage foreground" not in s:
        s = rep(s, c, c + "\t\t\t\t}\n", "stage.c health close")
    return s

def stagedef(s):
    s = rep(s, '#include "week6/week6.h"\n', '#include "week6/week6.h"\n#include "cr7/cr7.h"\n', "stagedef include")
    if "StageId_Cr7_1" not in s:
        i = s.rindex('};')
        s = s[:i].rstrip() + ',\n\t\n\t//CR7 (SIU)\n\t[StageId_Cr7_1] = {\n\t\t"\\\\CR7\\\\CR7.EXE;1", Cr7_SetPtr,\n\t\t"\\\\CR7\\\\CR7_1.MUS;1"\n\t}\n' + s[i:]
    return s

def menu(s):
    a = '\t\t\t\t{StageId_2_4,    "CLUCKED", false},\n'
    return rep(s, a, a + '\t\t\t\t{StageId_Cr7_1,  "CR7 SIU", true},\n', "menu.c mods page")

def makefile(s):
    s = rep(s, "src/week6/week6.c \\\n", "src/week6/week6.c \\\n       src/cr7/cr7.c \\\n", "Makefile srcs")
    s = rep(s, "OVERLAYSECTION ?= .menu .week1 .week2 .week3 .week4 .week6", "OVERLAYSECTION ?= .menu .week1 .week2 .week3 .week4 .week6 .cr7", "Makefile overlay")
    s = rep(s, "\tiso/week6/week6.exe\n", "\tiso/week6/week6.exe \\\n\tiso/cr7/cr7.exe\n", "Makefile all")
    if "iso/cr7/cr7.exe: Overlay.cr7" not in s:
        s = s.rstrip('\n') + "\niso/cr7/cr7.exe: Overlay.cr7 iso/stage/hud0.tim iso/cr7/hud1.tim iso/cr7/back0.tim iso/font/bold.tim\n"
    return s

def overlay_ld(s):
    if ".cr7" in s:
        return s
    i = s.index("\t\t.week6\n"); j = s.index("\t\t}\n", i) + 4
    return s[:j] + s[i:j].replace("week6", "cr7") + s[j:]

def mk_tim(s):
    s = rep(s, "\tiso/week7/back3.tim \\\n", "\tiso/week7/back3.tim \\\n\tiso/cr7/back0.tim \\\n\tiso/cr7/hud1.tim \\\n\tiso/cristiano/main.arc \\\n", "Makefile.tim list")
    s = rep(s, "# Clucky\n", "# Cristiano (CR7)\niso/cristiano/main.arc: iso/cristiano/idle0.tim iso/cristiano/idle1.tim iso/cristiano/idle2.tim iso/cristiano/left.tim iso/cristiano/down.tim iso/cristiano/up.tim iso/cristiano/right.tim\n\n# Clucky\n", "Makefile.tim rule")
    return s

def mk_toh(s):
    return rep(s, "\tsrc/iso/week4/hench.arc.h \\\n",
        "\tsrc/iso/week4/hench.arc.h \\\n\tsrc/iso/cristiano/main.arc.h \\\n\tsrc/iso/chart/cr7-easy.json.cht.h \\\n\tsrc/iso/chart/cr7.json.cht.h \\\n\tsrc/iso/chart/cr7-hard.json.cht.h \\\n", "Makefile.toh")

def mk_mus(s):
    return rep(s, "\tiso/music/thorns/thorns.mus\n", "\tiso/music/thorns/thorns.mus \\\n\tiso/music/cr7/cr7.mus\n", "Makefile.mus")

def xml(s):
    blk = ('\t\t\t<!-- CR7 (SIU) assets -->\n\t\t\t<dir name = "cr7">\n\t\t\t\t<!-- Overlay -->\n'
           '\t\t\t\t<file name = "cr7.exe" type = "data" source = "iso/cr7/cr7.exe"/>\n'
           '\t\t\t\t<file name = "cr7_1.mus" type = "data" source = "iso/music/cr7/cr7.mus"/>\n'
           '\t\t\t</dir>\n\t\t\t\n')
    if "iso/cr7/cr7.exe" in s:
        return s
    return rep(s, "\t\t</directory_tree>", blk + "\t\t</directory_tree>", "funkin.xml")

for path, fn in (("src/boot/stage.h", stage_h), ("src/boot/stage.c", stage_c),
                 ("src/boot/stagedef_disc1.h", stagedef), ("src/menu/menu.c", menu),
                 ("Makefile", makefile), ("overlay.ld", overlay_ld), ("Makefile.tim", mk_tim),
                 ("Makefile.toh", mk_toh), ("Makefile.mus", mk_mus), ("funkin.xml", xml)):
    edit(path, fn)
print("CR7 patch applied")
