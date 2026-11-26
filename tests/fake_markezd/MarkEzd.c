/*
 * Stand-in for MarkEzd.dll (EzCad2 SDK), for testing the agent's ctypes bindings on
 * 32-bit Windows without the laser. NOT the vendor DLL: it drives no hardware.
 *
 * Signatures follow the 2018 SDK manual (docs/sdk/EzCad2-SDK-Manual-2018.pdf):
 * TCHAR = wchar_t (Unicode), BOOL is 4 bytes, WORD& is a pointer. The calling
 * convention is chosen at build time: -DFAKE_STDCALL builds stdcall, else cdecl.
 *
 * Fake .ezd format (UTF-8 text), one named object per line:
 *   NAME=TEXT   a text object
 *   NAME        a named non-text object (e.g. a logo)
 * Special file names: "hang.ezd" never returns, "crash.ezd" crashes the process.
 *
 * Environment variables:
 *   FAKE_MARK_MS     duration of one mark in ms (default 500)
 *   FAKE_MARK_LOG    file to which each finished mark appends a UTF-8 line
 *   FAKE_INPUTS      value returned by lmc1_ReadPort (default 0)
 *   FAKE_NO_DEVICE   if set, lmc1_Initial returns 4 (LMC1_ERR_NODEVICE)
 */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>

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
static int g_count = 0;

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
    if (!name)
        return -1;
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
    if (env_int(L"FAKE_NO_DEVICE", 0))
        return 4; /* LMC1_ERR_NODEVICE */
    if (bTestMode != FALSE && bTestMode != TRUE)
        return 9; /* a garbled BOOL shows up as an unknown error */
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

static void log_mark(BOOL fly)
{
    wchar_t path[MAX_PATH];
    wchar_t line[MAXE * (NAMELEN + 2) + 32];
    char utf8[sizeof(line) * 2];
    HANDLE h;
    DWORD written;
    int i, n;

    if (GetEnvironmentVariableW(L"FAKE_MARK_LOG", path, MAX_PATH) == 0)
        return;
    if (g_rot != 0.0)
        swprintf(line, sizeof(line) / sizeof(line[0]), L"fly=%d|at=%.1f,%.1f|rot=%.4f@%.1f,%.1f", (int)fly,
                 g_dx, g_dy, g_rot, g_cx, g_cy);
    else if (g_dx != 0.0 || g_dy != 0.0)
        swprintf(line, sizeof(line) / sizeof(line[0]), L"fly=%d|at=%.1f,%.1f", (int)fly, g_dx, g_dy);
    else
        swprintf(line, sizeof(line) / sizeof(line[0]), L"fly=%d", (int)fly);
    for (i = 0; i < g_count; i++) {
        if (!g_is_text[i])
            continue;
        wcscat(line, L"|");
        wcscat(line, g_names[i]);
        wcscat(line, L"=");
        wcscat(line, g_texts[i]);
    }
    wcscat(line, L"\n");
    n = WideCharToMultiByte(CP_UTF8, 0, line, -1, utf8, (int)sizeof(utf8), NULL, NULL);
    h = CreateFileW(path, FILE_APPEND_DATA, FILE_SHARE_READ, NULL, OPEN_ALWAYS, 0, NULL);
    if (h == INVALID_HANDLE_VALUE)
        return;
    WriteFile(h, utf8, (DWORD)(n - 1), &written, NULL);
    CloseHandle(h);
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
        log_mark(bFlyMark);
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
    *dMinx = 10.0 + 5.0 * i;
    *dMaxx = 30.0 + 5.0 * i;
    *dMiny = 0.0;
    *dMaxy = 10.0;
    *dZ = 0.0;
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
    (void)dPosX; (void)dPosY; (void)dPosZ; (void)nAlign; (void)dTextRotateAngle; (void)nPenNo; (void)bHatchText;
    if (!g_init)
        return 11;
    if (g_count >= MAXE)
        return 1;
    copy_out(g_names[g_count], pEntName);
    copy_out(g_texts[g_count], pStr);
    g_is_text[g_count] = 1;
    g_count++;
    return 0;
}

/* Writes the stand-in's own format (NAME=TEXT lines, UTF-8), as lmc1_LoadEzdFile reads it. */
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
