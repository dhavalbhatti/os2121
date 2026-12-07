/* Relay the pinned Debian cdebconf frontend's real events to the visible OS2121
 * screen. Debian's original newt frontend remains active on its own console. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "frontend.h"
#include "question.h"

#define STATE "/run/os2121/"
struct frontend_module debconf_frontend_module;
static const struct frontend_module *native;
static char label[350];

static void publish(const char *phase, const char *message)
{
    if (access(STATE "complete", F_OK) == 0 || access(STATE "fallback", F_OK) == 0)
        return;
    char path[100];
    snprintf(path, sizeof(path), STATE "event-%ld", (long)getpid());
    FILE *out = fopen(path, "w");
    if (!out)
        return;
    fprintf(out, "%s\t", phase);
    for (size_t i = 0; message && message[i] && i < 350; ++i) {
        unsigned char c = (unsigned char)message[i];
        fputc(c < 32 || c == 127 ? ' ' : c, out);
    }
    fputc('\n', out);
    if (fclose(out) == 0)
        rename(path, STATE "status");
    unlink(path);
}

static void update(struct frontend *fe)
{
    int span = fe->progress_max - fe->progress_min;
    char phase[16] = "working";
    if (span > 0) {
        int percent = (int)(100L * (fe->progress_cur - fe->progress_min) / span);
        snprintf(phase, sizeof(phase), "%d", percent < 0 ? 0 : percent > 100 ? 100 : percent);
    }
    publish(phase, label[0] ? label : "Installing Magnesium");
}

static void describe(struct frontend *fe, struct question *q)
{
    char *description = q ? q_get_description(fe, q) : NULL;
    snprintf(label, sizeof(label), "%s", description ? description : "");
    free(description);
}

#include "questions.inc"

static int collect(struct frontend *fe)
{
    struct question *first = fe->questions;
    bool answered = false;
    for (struct question *q = first; q; q = q->next) {
        if (access(STATE "fallback", F_OK) != 0 && inline_question(fe, q)) {
            answered = true;
            continue;
        }
        if (access(STATE "fallback", F_OK) != 0) {
            char *description = q_get_description(fe, q);
            publish("manual", description && *description ? description : q->tag);
            free(description);
            while (access(STATE "fallback", F_OK) != 0)
                usleep(100000);
        }
        /* Earlier questions in this GO batch are already saved. Native newt
         * should open at the one the user is looking at, only after VT takeover. */
        struct question *previous = q->prev;
        q->prev = NULL;
        fe->questions = q;
        int result = native->go(fe);
        fe->questions = first;
        q->prev = previous;
        return result;
    }
    if (answered)
        publish("working", "Continuing installation");
    return DC_OK;
}

static void begin(struct frontend *fe, int min, int max, struct question *title)
{
    native->progress_start(fe, min, max, title);
    describe(fe, title);
    update(fe);
}

static int advance(struct frontend *fe, int value)
{
    int result = native->progress_set(fe, value);
    update(fe);
    return result;
}

static int detail(struct frontend *fe, struct question *q)
{
    int result = native->progress_info(fe, q);
    describe(fe, q);
    update(fe);
    return result;
}

__attribute__((constructor)) static void load_newt(void)
{
    void *module = dlopen("/usr/lib/cdebconf/frontend/newt.so", RTLD_NOW | RTLD_GLOBAL);
    if (module)
        native = dlsym(module, "debconf_frontend_module");
    if (!native || !native->go) {
        publish("error", "The installation console could not start.");
        _exit(70);
    }
    debconf_frontend_module = *native;
    debconf_frontend_module.go = collect;
    debconf_frontend_module.progress_start = begin;
    debconf_frontend_module.progress_set = advance;
    debconf_frontend_module.progress_info = detail;
}
