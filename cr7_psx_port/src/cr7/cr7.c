/*
  This Source Code Form is subject to the terms of the Mozilla Public
  License, v. 2.0. If a copy of the MPL was not distributed with this
  file, You can obtain one at http://mozilla.org/MPL/2.0/.
*/

#include "cr7.h"

#include "boot/stage.h"
#include "boot/archive.h"
#include "boot/main.h"
#include "boot/mem.h"
#include "boot/font.h"
#include "boot/timer.h"

#ifndef COUNT_OF
#define COUNT_OF(x) (sizeof(x) / sizeof(0[x]))
#endif

//Charts
static u8 cr7_cht_easy[] = {
	#include "iso/chart/cr7-easy.json.cht.h"
};
static u8 cr7_cht_normal[] = {
	#include "iso/chart/cr7.json.cht.h"
};
static u8 cr7_cht_hard[] = {
	#include "iso/chart/cr7-hard.json.cht.h"
};

static IO_Data cr7_cht[3] = {
	(IO_Data)cr7_cht_easy,
	(IO_Data)cr7_cht_normal,
	(IO_Data)cr7_cht_hard,
};

//Characters
//Boyfriend
#include "character/bf.c"

//Cristiano
#include "character/cristiano.c"

//Girlfriend
#include "character/gf.c"

static fixed_t Char_GF_GetParallax(Char_GF *this)
{
	(void)this;
	return FIXED_UNIT;
}

//CR7 textures
static Gfx_Tex cr7_tex_back0; //Stadium
static FontData cr7_font;     //Lyrics font

//CR7 events (original timings: 200 BPM, 1 step = 75 ms)
static const s16 cr7_flash_steps[] = {127, 255, 383, 416, 512, 636, 769, 895, 928, 1152};

static const struct
{
	s16 step;
	const char *text;
} cr7_lyrics[] = {
	{525, "ESTE"},
	{529, "PARTIDO"},
	{534, "VOY"},
	{537, "A GANAR"},
	{550, "NINO"},
	{558, "NO ME"},
	{561, "PODRAS"},
	{566, "DERROTAR"},
	{585, "JUNTO A MI AFICION"},
	{604, "GRITAREMOS"},
	{620, "SIUUUUUUUUUU"},
	{632, ""},
};

#define CR7_LYRIC_START 513 //Cristiano swaps to the lyrics sequence
#define CR7_LYRIC_END   635 //...and comes back

static u8 cr7_flash_i, cr7_lyric_i;
static fixed_t cr7_flash;     //1.0 = full white, fades out over 1 second
static const char *cr7_text;
static Note *cr7_drain_note;  //Next note to check for health drain

//CR7 background functions
static void Cr7_Load(void)
{
	//Load assets
	IO_Data overlay_data;
	
	Gfx_LoadTex(&stage.tex_hud0, overlay_data = Overlay_DataRead(), 0); Mem_Free(overlay_data); //hud0.tim
	Gfx_LoadTex(&stage.tex_hud1, overlay_data = Overlay_DataRead(), 0); Mem_Free(overlay_data); //hud1.tim (cr7)
	
	Gfx_LoadTex(&cr7_tex_back0, overlay_data = Overlay_DataRead(), 0); Mem_Free(overlay_data); //back0.tim
	FontData_Bold(&cr7_font, overlay_data = Overlay_DataRead()); Mem_Free(overlay_data); //bold.tim
	
	//Load characters
	stage.player = Char_BF_New(FIXED_DEC(60,1), FIXED_DEC(100,1));
	stage.opponent = Char_Cristiano_New(FIXED_DEC(-110,1), FIXED_DEC(100,1));
	stage.gf = Char_GF_New(FIXED_DEC(0,1), FIXED_DEC(-10,1));
	
	//Reset event state
	cr7_flash_i = cr7_lyric_i = 0;
	cr7_flash = 0;
	cr7_text = NULL;
	cr7_drain_note = NULL;
	stage.hide_hud = false;
}

static void Cr7_Tick(void)
{
	Char_Cristiano *opponent = (Char_Cristiano*)stage.opponent;
	
	//Step based events
	if (stage.flag & STAGE_FLAG_JUST_STEP)
	{
		//Camera flashes
		while (cr7_flash_i < COUNT_OF(cr7_flash_steps) && stage.song_step >= cr7_flash_steps[cr7_flash_i])
		{
			cr7_flash = FIXED_UNIT;
			cr7_flash_i++;
		}
		
		//Lyrics sequence: Cristiano leaves, lyrics are shown and the HUD is hidden
		boolean lyrics = (stage.song_step >= CR7_LYRIC_START && stage.song_step < CR7_LYRIC_END);
		opponent->hidden = lyrics;
		stage.hide_hud = (stage.song_step >= 520 && stage.song_step < CR7_LYRIC_END);
		
		//Lyric text
		while (cr7_lyric_i < COUNT_OF(cr7_lyrics) && stage.song_step >= cr7_lyrics[cr7_lyric_i].step)
		{
			cr7_text = cr7_lyrics[cr7_lyric_i].text;
			cr7_lyric_i++;
		}
	}
	
	//Fade flash
	if (cr7_flash > 0)
	{
		cr7_flash -= timer_dt;
		if (cr7_flash < 0)
			cr7_flash = 0;
	}
	
	//Health drain (opponent notes take a little of the player's health)
	if (stage.mode == StageMode_Normal)
	{
		if (cr7_drain_note == NULL)
			cr7_drain_note = stage.notes;
		
		for (; cr7_drain_note->pos != 0xFFFF && cr7_drain_note->pos <= (stage.note_scroll >> FIXED_SHIFT); cr7_drain_note++)
		{
			if ((cr7_drain_note->type & NOTE_FLAG_OPPONENT) && stage.player_state[0].health > 500)
				stage.player_state[0].health -= 100;
		}
	}
}

static void Cr7_DrawFG(void)
{
	//Draw lyrics
	if (cr7_text != NULL && cr7_text[0] != '\0')
		cr7_font.draw(&cr7_font, cr7_text, SCREEN_WIDTH2, SCREEN_HEIGHT2 - 56, FontAlign_Center);
	
	//Draw flash
	if (cr7_flash > 0)
	{
		u8 v = (cr7_flash * 0xFF) >> FIXED_SHIFT;
		RECT flash = {0, 0, SCREEN_WIDTH, SCREEN_HEIGHT};
		Gfx_BlendRect(&flash, v, v, v, 1);
	}
}

static void Cr7_DrawBG(void)
{
	fixed_t fx, fy;
	
	//Draw stadium (squashed 256x256 texture stretched to 16:9)
	fx = stage.camera.x >> 1;
	fy = stage.camera.y >> 1;
	
	RECT back_src = {0, 0, 255, 255};
	RECT_FIXED back_dst = {
		FIXED_DEC(-256,1) - fx,
		FIXED_DEC(-150,1) - fy,
		FIXED_DEC(512,1),
		FIXED_DEC(288,1)
	};
	
	Stage_DrawTex(&cr7_tex_back0, &back_src, &back_dst, stage.camera.bzoom);
}

static IO_Data Cr7_GetChart(void)
{
	return cr7_cht[stage.stage_diff];
}

static boolean Cr7_LoadScreen(void)
{
	return false;
}

static boolean Cr7_NextStage(void)
{
	return false;
}

void Cr7_SetPtr(void)
{
	//Set pointers
	stageoverlay_load = Cr7_Load;
	stageoverlay_tick = Cr7_Tick;
	stageoverlay_drawbg = Cr7_DrawBG;
	stageoverlay_drawmd = NULL;
	stageoverlay_drawfg = Cr7_DrawFG;
	stageoverlay_free = NULL;
	stageoverlay_getchart = Cr7_GetChart;
	stageoverlay_loadscreen = Cr7_LoadScreen;
	stageoverlay_nextstage = Cr7_NextStage;
}
