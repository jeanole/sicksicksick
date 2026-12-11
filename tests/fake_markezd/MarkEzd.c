/*
 * Stand-in for MarkEzd.dll (EzCad2 SDK), for testing the agent's ctypes bindings on
 * 32-bit Windows without the laser. NOT the vendor DLL: it drives no hardware.
 *
 * Signatures follow the 2018 SDK manual (see docs/sdk-notes.md; not included here):
 * TCHAR = wchar_t (Unicode), BOOL is 4 bytes, WORD& is a pointer. The calling
 * convention is chosen at build time: -DFAKE_STDCALL builds stdcall, else cdecl.
 *
 * Fake .ezd format (UTF-8 text), one object per line:
 *   NAME=TEXT   a text object
 *   NAME        a named non-text object (e.g. a logo)
 *   =TEXT       an unnamed text object
 *   ~           an unnamed non-text object
 * Special file names: "hang.ezd" never returns, "crash.ezd" crashes the process.
 * Pens: every lmc1_LoadEzdFile resets all 256 pens to values that depend on the pen number
 * (reset_pens); the signatures of the pen calls are those of the laser's own DLL.
 * A text object whose name starts with "SN" is a serial number (lmc1_IsVarText), one whose name
 * starts with "DM" or "QR" a barcode (lmc1_EntityIsBarcode). Text object i is in font "Arial",
 * 2.5 + i mm high (lmc1_GetTextEntParam2). An object whose pen is switched off is not marked.
 *
 * Environment variables:
 *   FAKE_MARK_MS     duration of one mark in ms (default 500)
 *   FAKE_MARK_LOG    file to which each finished mark or test burn appends a UTF-8 line
 *   FAKE_INPUTS      value returned by lmc1_ReadPort (default 0)
 *   FAKE_NO_DEVICE   if set, lmc1_Initial returns 4 (LMC1_ERR_NODEVICE), except in test mode (bTestMode)
 *   FAKE_LASER_READY value lmc1_IsLaserReady reports (default 1)
 */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>
#include <math.h>
#include <string.h>

#ifdef FAKE_STDCALL
#define CONV __stdcall
#else
#define CONV __cdecl
#endif
#define API(ret) __declspec(dllexport) ret CONV

#define MAXE 64
#define NAMELEN 256

static int g_init = 0;
static double g_dx = 0.0, g_dy = 0.0; /* layout offset set by lmc1_SetRotateMoveParam */
static double g_rot = 0.0, g_cx = 0.0, g_cy = 0.0; /* rotation (radians) and its centre */
static volatile LONG g_stop = 0;
static wchar_t g_names[MAXE][NAMELEN];
static wchar_t g_texts[MAXE][NAMELEN];
static int g_is_text[MAXE];
static int g_pen[MAXE];
static int g_has_box[MAXE];      /* 1 = g_box is set (objects added by lmc1_AddFileToLib) */
static double g_box[MAXE][4];
static int g_count = 0;

/* One pen: the settings lmc1_GetPenParam / lmc1_SetPenParam carry, plus on/off. */
typedef struct {
    int loops; double speed, power, current; int freq; double q_pulse;
    int start_tc, laser_off_tc, end_tc, poly_tc; double jump_speed; int jump_pos_tc, jump_dist_tc;
    double end_comp, acc_dist, point_time; BOOL pulse_point; int pulse_num; double fly_speed;
    BOOL disabled;
} PEN;
static PEN g_pens[256];

static void reset_pens(void)
{
    int n;
    for (n = 0; n < 256; n++) {
        PEN *p = &g_pens[n];
        p->loops = 1; p->speed = 100.0 * (n + 1); p->power = 10.0 + n; p->current = 0.0;
        p->freq = 20000 + 1000 * n; p->q_pulse = 1.5 + n;
        p->start_tc = 300; p->laser_off_tc = 100; p->end_tc = 300; p->poly_tc = 100 + n;
        p->jump_speed = 4000.0; p->jump_pos_tc = 500; p->jump_dist_tc = 100;
        p->end_comp = 0.0; p->acc_dist = 0.0; p->point_time = 0.1; p->pulse_point = FALSE; p->pulse_num = 1;
        p->fly_speed = 0.0; p->disabled = FALSE;
    }
}

static int env_int(const wchar_t *name, int dflt)
{
    wchar_t buf[32];
    if (GetEnvironmentVariableW(name, buf, 32) == 0)
        return dflt;
    return _wtoi(buf);
}

static int find(const wchar_t *name)
{
    int i;
    if (!name || !*name)
        return -1; /* an unnamed object cannot be found by name */
    for (i = 0; i < g_count; i++)
        if (wcscmp(g_names[i], name) == 0)
            return i;
    return -1;
}

static void copy_out(wchar_t *dst, const wchar_t *src)
{
    wcsncpy(dst, src, NAMELEN - 1);
    dst[NAMELEN - 1] = 0;
}

API(int) lmc1_Initial(wchar_t *strEzCadPath, BOOL bTestMode, HWND hOwenWnd)
{
    (void)hOwenWnd;
    if (!strEzCadPath || !*strEzCadPath)
        return 2; /* LMC1_ERR_NOFINDCFGFILE */
    if (GetFileAttributesW(strEzCadPath) == INVALID_FILE_ATTRIBUTES)
        return 2;
    if (bTestMode != FALSE && bTestMode != TRUE)
        return 9; /* a garbled BOOL shows up as an unknown error */
    if (env_int(L"FAKE_NO_DEVICE", 0) && !bTestMode)
        return 4; /* LMC1_ERR_NODEVICE; the SDK's test mode needs no board */
    g_init = 1;
    return 0;
}

API(int) lmc1_Close(void)
{
    g_init = 0;
    g_dx = g_dy = g_rot = g_cx = g_cy = 0.0;
    g_count = 0;
    return 0;
}

API(int) lmc1_LoadEzdFile(wchar_t *strFileName)
{
    HANDLE h;
    DWORD size, got;
    char *raw;
    wchar_t *text, *line, *next, *eq;
    int n;
    const wchar_t *base;

    if (!g_init)
        return 11; /* LMC1_ERR_NOINITIAL */
    reset_pens(); /* the pens come with the file */
    base = wcsrchr(strFileName, L'\\');
    base = base ? base + 1 : strFileName;
    if (wcscmp(base, L"hang.ezd") == 0)
        Sleep(INFINITE);
    if (wcscmp(base, L"crash.ezd") == 0)
        *(volatile int *)0 = 1; /* access violation, like a faulty DLL */

    h = CreateFileW(strFileName, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (h == INVALID_HANDLE_VALUE)
        return 12; /* LMC1_ERR_READFILE */
    size = GetFileSize(h, NULL);
    raw = (char *)malloc(size + 1);
    if (!ReadFile(h, raw, size, &got, NULL)) {
        CloseHandle(h);
        free(raw);
        return 12;
    }
    CloseHandle(h);
    n = MultiByteToWideChar(CP_UTF8, 0, raw, (int)got, NULL, 0);
    text = (wchar_t *)calloc(n + 1, sizeof(wchar_t));
    MultiByteToWideChar(CP_UTF8, 0, raw, (int)got, text, n);
    free(raw);

    g_count = 0;
    for (line = text; line && *line && g_count < MAXE; line = next) {
        next = wcschr(line, L'\n');
        if (next)
            *next++ = 0;
        n = (int)wcslen(line);
        if (n && line[n - 1] == L'\r')
            line[n - 1] = 0;
        if (!*line)
            continue;
        g_pen[g_count] = 0;
        g_has_box[g_count] = 0;
        if (wcscmp(line, L"~") == 0)
            line[0] = 0; /* unnamed non-text object */
        eq = wcschr(line, L'=');
        if (eq) {
            *eq = 0;
            copy_out(g_texts[g_count], eq + 1);
            g_is_text[g_count] = 1;
        } else {
            g_texts[g_count][0] = 0;
            g_is_text[g_count] = 0;
        }
        copy_out(g_names[g_count], line);
        g_count++;
    }
    free(text);
    return 0;
}

API(int) lmc1_GetEntityCount(void)
{
    return g_count;
}

API(int) lmc1_GetEntityName(int nEntityIndex, wchar_t szEntName[256])
{
    if (nEntityIndex < 0 || nEntityIndex >= g_count)
        return 18; /* LMC1_ERR_NOFINDENT */
    copy_out(szEntName, g_names[nEntityIndex]);
    return 0;
}

API(int) lmc1_GetTextByName(wchar_t *strTextName, wchar_t *strEntText)
{
    int i = find(strTextName);
    if (i < 0)
        return 18;
    if (!g_is_text[i])
        return 16; /* LMC1_ERR_NOTTEXT */
    copy_out(strEntText, g_texts[i]);
    return 0;
}

API(int) lmc1_ChangeTextByName(wchar_t *strTextName, wchar_t *strTextNew)
{
    int i = find(strTextName);
    if (i < 0)
        return 18;
    if (!g_is_text[i])
        return 16;
    copy_out(g_texts[i], strTextNew);
    return 0;
}

static int run_for(int ms)
{
    int waited;
    for (waited = 0; waited < ms; waited += 10) {
        if (InterlockedCompareExchange(&g_stop, 0, 0))
            return 8; /* LMC1_ERR_USERSTOP */
        Sleep(10);
    }
    return 0;
}

API(int) lmc1_RedLightMark(void)
{
    if (!g_init)
        return 11;
    InterlockedExchange(&g_stop, 0);
    return run_for(50);
}

static void append_log(const wchar_t *line)
{
    wchar_t path[MAX_PATH];
    char utf8[MAXE * (NAMELEN + 2) * 4 + 128];
    HANDLE h;
    DWORD written;
    int n;

    if (GetEnvironmentVariableW(L"FAKE_MARK_LOG", path, MAX_PATH) == 0)
        return;
    n = WideCharToMultiByte(CP_UTF8, 0, line, -1, utf8, (int)sizeof(utf8), NULL, NULL);
    h = CreateFileW(path, FILE_APPEND_DATA, FILE_SHARE_READ, NULL, OPEN_ALWAYS, 0, NULL);
    if (h == INVALID_HANDLE_VALUE)
        return;
    WriteFile(h, utf8, (DWORD)(n - 1), &written, NULL);
    CloseHandle(h);
}

static int pen_off(int i);

/* only: -1 = every text object, else just object ONLY (lmc1_MarkEntity). */
static void log_mark(BOOL fly, int only)
{
    wchar_t line[MAXE * (NAMELEN + 2) + 64];
    int i;

    if (only >= 0)
        swprintf(line, sizeof(line) / sizeof(line[0]), L"entity=%ls", g_names[only]);
    else if (g_rot != 0.0)
        swprintf(line, sizeof(line) / sizeof(line[0]), L"fly=%d|at=%.1f,%.1f|rot=%.4f@%.1f,%.1f", (int)fly,
                 g_dx, g_dy, g_rot, g_cx, g_cy);
    else if (g_dx != 0.0 || g_dy != 0.0)
        swprintf(line, sizeof(line) / sizeof(line[0]), L"fly=%d|at=%.1f,%.1f", (int)fly, g_dx, g_dy);
    else
        swprintf(line, sizeof(line) / sizeof(line[0]), L"fly=%d", (int)fly);
    for (i = 0; i < g_count; i++) {
        if (!g_is_text[i] || pen_off(i) || (only >= 0 && i != only))
            continue;
        wcscat(line, L"|");
        wcscat(line, g_names[i]);
        wcscat(line, L"=");
        wcscat(line, g_texts[i]);
    }
    wcscat(line, L"\n");
    append_log(line);
}

/* Blocks until the mark is complete, like the real lmc1_Mark (manual p. 4). */
API(int) lmc1_Mark(BOOL bFlyMark)
{
    int code;
    if (!g_init)
        return 11;
    if (bFlyMark != FALSE && bFlyMark != TRUE)
        return 9;
    InterlockedExchange(&g_stop, 0);
    code = run_for(env_int(L"FAKE_MARK_MS", 500));
    if (code == 0)
        log_mark(bFlyMark, -1);
    return code;
}

/* Called from a second thread while lmc1_Mark blocks (manual p. 6). */
API(int) lmc1_StopMark(void)
{
    InterlockedExchange(&g_stop, 1);
    return 0;
}

/* Absolute transform for the next mark (2018 manual p. 3): rotate about the centre, then move. */
API(void) lmc1_SetRotateMoveParam(double dMoveX, double dMoveY, double dCenterX, double dCenterY, double dRotateAng)
{
    g_dx = dMoveX;
    g_dy = dMoveY;
    g_cx = dCenterX;
    g_cy = dCenterY;
    g_rot = dRotateAng;
}

/* Bounding box of a named object (2018 manual p. 8). The stand-in puts object i at
   x = 10 + 5i .. 30 + 5i, y = 0 .. 10 mm. */
API(int) lmc1_GetEntSize(wchar_t *pEntName, double *dMinx, double *dMiny, double *dMaxx, double *dMaxy,
                         double *dZ)
{
    int i = find(pEntName);
    if (i < 0)
        return 18;
    if (g_has_box[i]) {
        *dMinx = g_box[i][0];
        *dMiny = g_box[i][1];
        *dMaxx = g_box[i][2];
        *dMaxy = g_box[i][3];
    } else {
        *dMinx = 10.0 + 5.0 * i;
        *dMaxx = 30.0 + 5.0 * i;
        *dMiny = 0.0;
        *dMaxy = 10.0;
    }
    *dZ = 0.0;
    return 0;
}

/* Name an object by its index (2018 manual p. 11); "" makes it unnamed again. */
API(int) lmc1_SetEntityName(int nEntityIndex, wchar_t *pEntName)
{
    if (nEntityIndex < 0 || nEntityIndex >= g_count || !pEntName)
        return 18;
    copy_out(g_names[nEntityIndex], pEntName);
    return 0;
}

/* Pens, with the argument types the laser's own DLL has (docs/sdk-notes.md "Pen parameters"). */
API(int) lmc1_GetPenParam(int nPenNo, int *nMarkLoop, double *dMarkSpeed, double *dPowerRatio, double *dCurrent,
                          int *nFreq, double *dQPulseWidth, int *nStartTC, int *nLaserOffTC, int *nEndTC, int *nPolyTC,
                          double *dJumpSpeed, int *nJumpPosTC, int *nJumpDistTC, double *dEndComp, double *dAccDist,
                          double *dPointTime, BOOL *bPulsePointMode, int *nPulseNum, double *dFlySpeed)
{
    PEN *p;
    if (nPenNo < 0 || nPenNo > 255)
        return 15; /* LMC1_ERR_PENNO */
    if (!g_init)
        return 11;
    p = &g_pens[nPenNo];
    *nMarkLoop = p->loops; *dMarkSpeed = p->speed; *dPowerRatio = p->power; *dCurrent = p->current;
    *nFreq = p->freq; *dQPulseWidth = p->q_pulse; *nStartTC = p->start_tc; *nLaserOffTC = p->laser_off_tc;
    *nEndTC = p->end_tc; *nPolyTC = p->poly_tc; *dJumpSpeed = p->jump_speed; *nJumpPosTC = p->jump_pos_tc;
    *nJumpDistTC = p->jump_dist_tc; *dEndComp = p->end_comp; *dAccDist = p->acc_dist; *dPointTime = p->point_time;
    *bPulsePointMode = p->pulse_point; *nPulseNum = p->pulse_num; *dFlySpeed = p->fly_speed;
    return 0;
}

/* Values, not references; like the real DLL it also switches the pen on. */
API(int) lmc1_SetPenParam(int nPenNo, int nMarkLoop, double dMarkSpeed, double dPowerRatio, double dCurrent,
                          int nFreq, double dQPulseWidth, int nStartTC, int nLaserOffTC, int nEndTC, int nPolyTC,
                          double dJumpSpeed, int nJumpPosTC, int nJumpDistTC, double dEndComp, double dAccDist,
                          double dPointTime, BOOL bPulsePointMode, int nPulseNum, double dFlySpeed)
{
    PEN *p;
    if (nPenNo < 0 || nPenNo > 255)
        return 15;
    if (!g_init)
        return 11;
    p = &g_pens[nPenNo];
    p->loops = nMarkLoop; p->speed = dMarkSpeed; p->power = dPowerRatio; p->current = dCurrent;
    p->freq = nFreq; p->q_pulse = dQPulseWidth; p->start_tc = nStartTC; p->laser_off_tc = nLaserOffTC;
    p->end_tc = nEndTC; p->poly_tc = nPolyTC; p->jump_speed = dJumpSpeed; p->jump_pos_tc = nJumpPosTC;
    p->jump_dist_tc = nJumpDistTC; p->end_comp = dEndComp; p->acc_dist = dAccDist; p->point_time = dPointTime;
    p->pulse_point = bPulsePointMode; p->pulse_num = nPulseNum; p->fly_speed = dFlySpeed;
    p->disabled = FALSE;
    return 0;
}

API(int) lmc1_GetPenDisableState(int nPenNo, BOOL *bDisableMark)
{
    if (nPenNo < 0 || nPenNo > 255)
        return 15;
    *bDisableMark = g_pens[nPenNo].disabled;
    return 0;
}

API(int) lmc1_GetPenName(int nPenNo, wchar_t *sPenName)
{
    if (nPenNo < 0 || nPenNo > 255)
        return 15;
    swprintf(sPenName, NAMELEN, L"Pen %d", nPenNo);
    return 0;
}

/* Pen of a named object (2018 manual p. 24): the pen number itself, not an error code. */
API(int) lmc1_GetPenNumberFromEnt(wchar_t *pEntName)
{
    int i = find(pEntName);
    return i < 0 ? -1 : g_pen[i];
}

/* Add a file as one object (2018 manual p. 33). The stand-in reads no file: every file is a
   20 x 10 mm object times dRatio, its nAlign point (0..8, as for text, p. 30) on (dPosX, dPosY). */
API(int) lmc1_AddFileToLib(wchar_t *pFileName, wchar_t *pEntName, double dPosX, double dPosY, double dPosZ,
                           int nAlign, double dRatio, int nPenNo, BOOL bHatchFile)
{
    static const double fx[9] = {0.0, 0.5, 1.0, 1.0, 1.0, 0.5, 0.0, 0.0, 0.5};
    static const double fy[9] = {0.0, 0.0, 0.0, 0.5, 1.0, 1.0, 1.0, 0.5, 0.5};
    double w, h;
    (void)dPosZ;
    if (!g_init)
        return 11;
    if (!pFileName || GetFileAttributesW(pFileName) == INVALID_FILE_ATTRIBUTES)
        return 12; /* LMC1_ERR_READFILE */
    if (nPenNo < 0 || nPenNo > 255)
        return 15; /* LMC1_ERR_PENNO */
    if (nAlign < 0 || nAlign > 8 || dRatio <= 0.0 || (bHatchFile != FALSE && bHatchFile != TRUE))
        return 9; /* a garbled argument shows up as an unknown error */
    if (g_count >= MAXE)
        return 1;
    w = 20.0 * dRatio;
    h = 10.0 * dRatio;
    copy_out(g_names[g_count], pEntName ? pEntName : L"");
    g_texts[g_count][0] = 0;
    g_is_text[g_count] = 0;
    g_pen[g_count] = nPenNo;
    g_has_box[g_count] = 1;
    g_box[g_count][0] = dPosX - fx[nAlign] * w;
    g_box[g_count][1] = dPosY - fy[nAlign] * h;
    g_box[g_count][2] = g_box[g_count][0] + w;
    g_box[g_count][3] = g_box[g_count][1] + h;
    g_count++;
    return 0;
}

API(int) lmc1_ReadPort(WORD *data)
{
    if (!g_init)
        return 11;
    *data = (WORD)env_int(L"FAKE_INPUTS", 0);
    return 0;
}

/* Outputs (2018 manual p. 14). FAKE_OUTPUT_LOG gets one line per write: the value in decimal. */
static WORD g_out = 0;

API(int) lmc1_WritePort(WORD data)
{
    wchar_t path[MAX_PATH];
    char line[16];
    HANDLE h;
    DWORD put;
    int n;

    if (!g_init)
        return 11;
    g_out = data;
    if (GetEnvironmentVariableW(L"FAKE_OUTPUT_LOG", path, MAX_PATH)) {
        h = CreateFileW(path, FILE_APPEND_DATA, FILE_SHARE_READ, NULL, OPEN_ALWAYS, 0, NULL);
        if (h != INVALID_HANDLE_VALUE) {
            n = sprintf(line, "%u\n", (unsigned)data);
            WriteFile(h, line, (DWORD)n, &put, NULL);
            CloseHandle(h);
        }
    }
    return 0;
}

API(int) lmc1_GetOutPort(WORD *data)
{
    if (!g_init)
        return 11;
    *data = g_out;
    return 0;
}

/* Building a test file (2018 manual p. 4, 37, 38). */
API(int) lmc1_ClearEntLib(void)
{
    if (!g_init)
        return 11;
    g_count = 0;
    return 0;
}

API(int) lmc1_AddTextToLib(wchar_t *pStr, wchar_t *pEntName, double dPosX, double dPosY, double dPosZ, int nAlign,
                           double dTextRotateAngle, int nPenNo, BOOL bHatchText)
{
    (void)dPosX; (void)dPosY; (void)dPosZ; (void)nAlign; (void)dTextRotateAngle; (void)bHatchText;
    if (!g_init)
        return 11;
    if (g_count >= MAXE)
        return 1;
    copy_out(g_names[g_count], pEntName);
    copy_out(g_texts[g_count], pStr);
    g_is_text[g_count] = 1;
    g_pen[g_count] = nPenNo;
    g_has_box[g_count] = 0;
    g_count++;
    return 0;
}

/* Writes the stand-in's own format (see the top of this file), as lmc1_LoadEzdFile reads it. */
API(int) lmc1_SaveEntLibToFile(wchar_t *strFileName)
{
    HANDLE h;
    DWORD put;
    char line[4 * NAMELEN * 2 + 4];
    int i, n;

    if (!g_init)
        return 11;
    h = CreateFileW(strFileName, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, 0, NULL);
    if (h == INVALID_HANDLE_VALUE)
        return 17; /* LMC1_ERR_SAVEFILE */
    for (i = 0; i < g_count; i++) {
        n = WideCharToMultiByte(CP_UTF8, 0, g_names[i], -1, line, (int)sizeof(line), NULL, NULL) - 1;
        if (!g_is_text[i] && n == 0)
            line[n++] = '~'; /* unnamed non-text object */
        if (g_is_text[i]) {
            line[n++] = '=';
            n += WideCharToMultiByte(CP_UTF8, 0, g_texts[i], -1, line + n, (int)sizeof(line) - n, NULL, NULL) - 1;
        }
        line[n++] = '\n';
        WriteFile(h, line, (DWORD)n, &put, NULL);
    }
    CloseHandle(h);
    return 0;
}

/* ---- Extras: pen colour, wobble, pen off; red-light modes; one object; serial, barcode and font
   of a text object; fonts; board status; test burns. Signatures as in the laser's own DLL. ---- */

static int pen_off(int i)
{
    return g_pen[i] >= 0 && g_pen[i] <= 255 && g_pens[g_pen[i]].disabled;
}

API(int) lmc1_GetPenColor(int nPenNo, int *clr)
{
    if (nPenNo < 0 || nPenNo > 255)
        return 15;
    *clr = (int)RGB(nPenNo, 0, 255 - nPenNo); /* COLORREF 0x00bbggrr */
    return 0;
}

/* Like lmc1_GetPenParam for its first 14 settings, then SPI wave, wobble on, diameter, distance. */
API(int) lmc1_GetPenParam2(int nPenNo, int *nMarkLoop, double *dMarkSpeed, double *dPowerRatio, double *dCurrent,
                           int *nFreq, double *dQPulseWidth, int *nStartTC, int *nLaserOffTC, int *nEndTC,
                           int *nPolyTC, double *dJumpSpeed, int *nJumpPosTC, int *nJumpDistTC, double *dPointTime,
                           int *nSpiWave, BOOL *bWobbleMode, double *dWobbleDiameter, double *dWobbleDist)
{
    PEN *p;
    if (nPenNo < 0 || nPenNo > 255)
        return 15;
    if (!g_init)
        return 11;
    p = &g_pens[nPenNo];
    *nMarkLoop = p->loops; *dMarkSpeed = p->speed; *dPowerRatio = p->power; *dCurrent = p->current;
    *nFreq = p->freq; *dQPulseWidth = p->q_pulse; *nStartTC = p->start_tc; *nLaserOffTC = p->laser_off_tc;
    *nEndTC = p->end_tc; *nPolyTC = p->poly_tc; *dJumpSpeed = p->jump_speed; *nJumpPosTC = p->jump_pos_tc;
    *nJumpDistTC = p->jump_dist_tc; *dPointTime = p->point_time;
    *nSpiWave = nPenNo; *bWobbleMode = nPenNo % 2 ? TRUE : FALSE;
    *dWobbleDiameter = 0.1 * nPenNo; *dWobbleDist = 0.05 * nPenNo;
    return 0;
}

API(int) lmc1_SetPenDisableState(int nPenNo, BOOL bDisableMark)
{
    if (nPenNo < 0 || nPenNo > 255)
        return 15;
    if (bDisableMark != FALSE && bDisableMark != TRUE)
        return 9;
    g_pens[nPenNo].disabled = bDisableMark;
    return 0;
}

API(int) lmc1_RedLightMarkContour(void)
{
    if (!g_init)
        return 11;
    InterlockedExchange(&g_stop, 0);
    return run_for(50);
}

API(int) lmc1_RedLightMarkByEnt(wchar_t *strEntName, BOOL bContour)
{
    if (!g_init)
        return 11;
    if (find(strEntName) < 0)
        return 18;
    if (bContour != FALSE && bContour != TRUE)
        return 9;
    InterlockedExchange(&g_stop, 0);
    return run_for(50);
}

API(int) lmc1_MarkEntity(wchar_t *strEntName)
{
    int i, code;
    if (!g_init)
        return 11;
    i = find(strEntName);
    if (i < 0)
        return 18;
    InterlockedExchange(&g_stop, 0);
    code = run_for(env_int(L"FAKE_MARK_MS", 500) / 2);
    if (code == 0)
        log_mark(FALSE, i);
    return code;
}

API(int) lmc1_IsVarText(wchar_t *strTextName, int *bVar)
{
    int i;
    if (!g_init)
        return 11;
    i = find(strTextName);
    if (i < 0)
        return 18;
    if (!g_is_text[i])
        return 16;
    *bVar = wcsncmp(g_names[i], L"SN", 2) == 0;
    return 0;
}

/* 1 or 0, not an error code (an unknown object is no barcode). */
API(int) lmc1_EntityIsBarcode(wchar_t *strEntName)
{
    int i = find(strEntName);
    if (i < 0 || !g_is_text[i])
        return 0;
    return wcsncmp(g_names[i], L"DM", 2) == 0 || wcsncmp(g_names[i], L"QR", 2) == 0;
}

API(int) lmc1_GetTextEntParam2(wchar_t *strTextName, wchar_t *sFontName, double *dCharHeight, double *dCharWidth,
                               double *dCharAngle, double *dCharSpace, double *dLineSpace, double *dSpaceWidth,
                               BOOL *bEqualCharWidth)
{
    int i;
    if (!g_init)
        return 11;
    i = find(strTextName);
    if (i < 0)
        return 18;
    if (!g_is_text[i])
        return 16;
    wcscpy(sFontName, L"Arial");
    *dCharHeight = 2.5 + i; *dCharWidth = 2.0 + i; *dCharAngle = 0.0; *dCharSpace = 0.25;
    *dLineSpace = 1.0; *dSpaceWidth = 1.25; *bEqualCharWidth = i % 2 ? TRUE : FALSE;
    return 0;
}

static const wchar_t *g_fonts[] = {L"Arial", L"Romans", L"Barcode"};
static const DWORD g_font_attrib[] = {0x2, 0x10, 0x8}; /* TrueType, SHX, barcode */

API(int) lmc1_GetFontRecordCount(int *nFontNum)
{
    if (!g_init)
        return 11;
    *nFontNum = 3;
    return 0;
}

API(int) lmc1_GetFontRecord(int nFontIndex, wchar_t *szFontName, DWORD *dwFontAttrib)
{
    if (!g_init)
        return 11;
    if (nFontIndex < 0 || nFontIndex >= 3)
        return 14; /* LMC1_ERR_NOFINDFONT */
    copy_out(szFontName, g_fonts[nFontIndex]);
    *dwFontAttrib = g_font_attrib[nFontIndex];
    return 0;
}

API(int) lmc1_IsLaserReady(int *bReady)
{
    if (!g_init)
        return 11;
    *bReady = env_int(L"FAKE_LASER_READY", 1);
    return 0;
}

API(int) lmc1_GetBoardType(int *nType)
{
    if (!g_init)
        return 11;
    *nType = 2;
    return 0;
}

API(int) lmc1_GetCardSN(int *nSN)
{
    if (!g_init)
        return 4;
    *nSN = 12345;
    return 0;
}

API(int) lmc1_IsDemoState(void)
{
    return 0;
}

static int burn(const wchar_t *what)
{
    int code;
    wchar_t line[256];
    if (!g_init)
        return 11;
    InterlockedExchange(&g_stop, 0);
    code = run_for(100);
    if (code == 0) {
        swprintf(line, 256, L"%ls\n", what);
        append_log(line);
    }
    return code;
}

API(int) lmc1_MarkLine(double x1, double y1, double x2, double y2, int pen)
{
    wchar_t what[160];
    if (pen < 0 || pen > 255)
        return 15;
    swprintf(what, 160, L"line=%.2f,%.2f,%.2f,%.2f|pen=%d", x1, y1, x2, y2, pen);
    return burn(what);
}

API(int) lmc1_MarkPoint(double x, double y, double delay, int pen)
{
    wchar_t what[160];
    if (pen < 0 || pen > 255)
        return 15;
    swprintf(what, 160, L"point=%.2f,%.2f|ms=%.1f|pen=%d", x, y, delay, pen);
    return burn(what);
}

API(int) lmc1_MarkCrossLines(int n, double *pts, double dHalf)
{
    wchar_t what[200];
    if (n < 1 || !pts)
        return 9;
    swprintf(what, 200, L"crosses=%d|first=%.2f,%.2f|last=%.2f,%.2f|half=%.2f", n, pts[0], pts[1],
             pts[2 * n - 2], pts[2 * n - 1], dHalf);
    return burn(what);
}

API(int) lmc1_MarkStdCheckLines(void)
{
    return burn(L"check_lines");
}

/* ---- The template editor (2018 manual p. 9-12, 24). Boxes as lmc1_GetEntSize reports them; the
   stand-in's file format keeps none of it but names and texts. ---- */

/* By index, as lmc1_GetEntSize gives it: an unnamed object has no name to look it up by. */
static void ensure_box(int i)
{
    if (g_has_box[i])
        return;
    g_box[i][0] = 10.0 + 5.0 * i;
    g_box[i][1] = 0.0;
    g_box[i][2] = 30.0 + 5.0 * i;
    g_box[i][3] = 10.0;
    g_has_box[i] = 1;
}

API(int) lmc1_MoveEnt(wchar_t *pEntName, double dMovex, double dMovey)
{
    int i = find(pEntName);
    if (!g_init)
        return 11;
    if (i < 0)
        return 18;
    ensure_box(i);
    g_box[i][0] += dMovex; g_box[i][2] += dMovex;
    g_box[i][1] += dMovey; g_box[i][3] += dMovey;
    return 0;
}

API(int) lmc1_ScaleEnt(wchar_t *pEntName, double dCenx, double dCeny, double dScalex, double dScaley)
{
    int i = find(pEntName);
    double a, b;
    if (!g_init)
        return 11;
    if (i < 0)
        return 18;
    ensure_box(i);
    a = dCenx + (g_box[i][0] - dCenx) * dScalex; b = dCenx + (g_box[i][2] - dCenx) * dScalex;
    g_box[i][0] = a < b ? a : b; g_box[i][2] = a < b ? b : a;
    a = dCeny + (g_box[i][1] - dCeny) * dScaley; b = dCeny + (g_box[i][3] - dCeny) * dScaley;
    g_box[i][1] = a < b ? a : b; g_box[i][3] = a < b ? b : a;
    return 0;
}

/* The angle in degrees, as in the laser's own DLL (it multiplies by pi/180). */
API(int) lmc1_RotateEnt(wchar_t *pEntName, double dCenx, double dCeny, double dAngle)
{
    int i = find(pEntName), k;
    double r = dAngle * 3.14159265358979323846 / 180.0, c = cos(r), s = sin(r), x, y, px, py, nb[4] = {0, 0, 0, 0};
    if (!g_init)
        return 11;
    if (i < 0)
        return 18;
    ensure_box(i);
    for (k = 0; k < 4; k++) {
        x = g_box[i][(k & 1) ? 2 : 0] - dCenx;
        y = g_box[i][(k & 2) ? 3 : 1] - dCeny;
        px = dCenx + x * c - y * s;
        py = dCeny + x * s + y * c;
        if (k == 0 || px < nb[0]) nb[0] = px;
        if (k == 0 || py < nb[1]) nb[1] = py;
        if (k == 0 || px > nb[2]) nb[2] = px;
        if (k == 0 || py > nb[3]) nb[3] = py;
    }
    memcpy(g_box[i], nb, sizeof(nb));
    return 0;
}

API(int) lmc1_DeleteEnt(wchar_t *pEntName)
{
    int i = find(pEntName), k;
    if (!g_init)
        return 11;
    if (i < 0)
        return 18;
    for (k = i; k + 1 < g_count; k++) {
        memcpy(g_names[k], g_names[k + 1], sizeof(g_names[k]));
        memcpy(g_texts[k], g_texts[k + 1], sizeof(g_texts[k]));
        g_is_text[k] = g_is_text[k + 1];
        g_pen[k] = g_pen[k + 1];
        g_has_box[k] = g_has_box[k + 1];
        memcpy(g_box[k], g_box[k + 1], sizeof(g_box[k]));
    }
    g_count--;
    return 0;
}

/* Every object of that name gets the new one (2018 manual p. 12). */
API(int) lmc1_ChangeEntName(wchar_t *pEntName, wchar_t *pNewEntName)
{
    int i, n = 0;
    wchar_t old[NAMELEN];
    if (!g_init)
        return 11;
    if (!pEntName || !*pEntName || !pNewEntName)
        return 18;
    copy_out(old, pEntName);
    for (i = 0; i < g_count; i++)
        if (wcscmp(g_names[i], old) == 0) {
            copy_out(g_names[i], pNewEntName);
            n++;
        }
    return n ? 0 : 18;
}

API(int) lmc1_SetEntAllChildPen(wchar_t *pEntName, int nPenNo)
{
    int i = find(pEntName);
    if (!g_init)
        return 11;
    if (i < 0)
        return 18;
    if (nPenNo < 0 || nPenNo > 255)
        return 15;
    g_pen[i] = nPenNo;
    return 0;
}

/* Every object as lines, as the laser's DLL hands them out (MarkEzd.dll 0x1000aebb): an array of
   *count pointers to {pen, flag, n, x[], y[]}. The stand-in draws each object's box, closed. */
typedef struct {
    int pen;
    int flag;
    int n;
    double *x;
    double *y;
} Curve;

API(void *) lmc1_GetAllCurveFromLib(int *pCount)
{
    Curve **out;
    int i;
    *pCount = 0;
    if (!g_init || g_count <= 0)
        return NULL;
    out = (Curve **)malloc(sizeof(Curve *) * g_count);
    for (i = 0; i < g_count; i++) {
        Curve *c = (Curve *)malloc(sizeof(Curve));
        ensure_box(i);
        c->pen = g_pen[i];
        c->flag = 1;
        c->n = 5;
        c->x = (double *)malloc(sizeof(double) * 5);
        c->y = (double *)malloc(sizeof(double) * 5);
        c->x[0] = g_box[i][0]; c->y[0] = g_box[i][1];
        c->x[1] = g_box[i][2]; c->y[1] = g_box[i][1];
        c->x[2] = g_box[i][2]; c->y[2] = g_box[i][3];
        c->x[3] = g_box[i][0]; c->y[3] = g_box[i][3];
        c->x[4] = g_box[i][0]; c->y[4] = g_box[i][1];
        out[i] = c;
    }
    *pCount = g_count;
    return out;
}

API(void) lmc1_DestroyAllCurve(void *pCurves, int nCount)
{
    Curve **c = (Curve **)pCurves;
    int i;
    if (!c)
        return;
    for (i = 0; i < nCount; i++) {
        free(c[i]->x);
        free(c[i]->y);
        free(c[i]);
    }
    free(c);
}
