/* Inline display and reply for one queued Debian question, using private
 * initramfs files. Never log the answer or publish a saved password. */
#include <errno.h>
#include <syslog.h>
#include "template.h"

extern int strgetargc(const char *);
extern int strchoicesplitsort(const char *, const char *, const char *,
                             char **, char **, int *, size_t);

struct options {
    int count;
    char **labels;
    char **values;
    int *order;
};

static void release_options(struct options *options)
{
    for (int i = 0; i < options->count; ++i) {
        free(options->labels ? options->labels[i] : NULL);
        free(options->values ? options->values[i] : NULL);
    }
    free(options->labels);
    free(options->values);
    free(options->order);
}

static bool load_options(struct frontend *fe, struct question *q, struct options *o)
{
    char *values = q_get_choices_vals(fe, q);
    char *labels = q_get_choices(fe, q);
    char *indices = q_get_indices(fe, q);
    int n = strgetargc(values);
    bool ok = false;
    if (n > 0 && n <= 1024 && labels) {
        o->count = n;
        o->values = calloc(n, sizeof(*o->values));
        o->labels = calloc(n, sizeof(*o->labels));
        o->order = calloc(n, sizeof(*o->order));
        if (o->values && o->labels && o->order)
            ok = strchoicesplitsort(values, labels, indices, o->values,
                                    o->labels, o->order, n) == n;
    }
    free(values);
    free(labels);
    free(indices);
    return ok;
}

static void write_line(FILE *file, const char *value)
{
    for (; value && *value; ++value) {
        unsigned char c = (unsigned char)*value;
        fputc(c >= 32 && c != 127 ? c : ' ', file);
    }
    fputc('\n', file);
}

static bool save_question(struct frontend *fe, struct question *q, const char *token,
                          const struct options *o)
{
    FILE *out = fopen(STATE "question.new", "w");
    if (!out)
        return false;
    char *brief = q_get_description(fe, q);
    char *detail = q_get_extended_description(fe, q);
    const char *kind = q->template->type;
    const char *existing = strcmp(kind, "password") ? question_getvalue(q, "C") : NULL;
    write_line(out, token);
    write_line(out, kind);
    write_line(out, brief && *brief ? brief : q->tag);
    write_line(out, detail);
    if (o->count) {
        int selected = -1;
        for (int i = 0; i < o->count; ++i)
            if (existing && !strcmp(existing, o->values[o->order[i]]))
                selected = i;
        fprintf(out, "%d\n", selected);
        for (int i = 0; i < o->count; ++i)
            write_line(out, o->labels[i]);
    } else {
        write_line(out, existing);
    }
    free(brief);
    free(detail);
    bool ok = !ferror(out);
    if (fclose(out))
        ok = false;
    return ok && rename(STATE "question.new", STATE "question") == 0;
}

enum reply_state { no_reply, committed_reply, rejected_reply };

static enum reply_state save_reply(struct frontend *fe, struct question *q, const char *token,
                       const struct options *options)
{
    FILE *in = fopen(STATE "answer", "r");
    if (!in)
        return errno == ENOENT ? no_reply : rejected_reply;
    char *identifier = NULL, *value = NULL;
    size_t id_size = 0, value_size = 0;
    ssize_t n = getline(&identifier, &id_size, in);
    if (n > 0 && identifier[n-1] == '\n')
        identifier[--n] = 0;
    bool current = n > 0 && !strcmp(identifier, token);
    bool ok;
    n = current ? getline(&value, &value_size, in) : -1;
    ok = n > 0 && n <= 8193 && value[n-1] == '\n';
    if (ok)
        value[--n] = 0;
    fclose(in);
    unlink(STATE "answer");
    const char *answer = value;
    const char *kind = q->template->type;
    if (ok && options->count) {
        errno = 0;
        char *end = NULL;
        long selected = strtol(value, &end, 10);
        ok = !errno && end != value && !*end && selected >= 0 && selected < options->count;
        if (ok)
            answer = options->values[options->order[selected]];
    } else if (ok && !strcmp(kind, "boolean")) {
        ok = !strcmp(value, "true") || !strcmp(value, "false");
    }
    if (ok) {
        if (strcmp(kind, "note") && strcmp(kind, "error"))
            question_setvalue(q, answer);
        ok = frontend_qdb_set(fe->qdb, q, NULL) != 0;
    }
    if (value)
        explicit_bzero(value, value_size);
    free(value);
    free(identifier);
    if (!current)
        return no_reply;
    return ok ? committed_reply : rejected_reply;
}

static bool inline_question(struct frontend *fe, struct question *q)
{
    const char *type = q->template->type;
    struct options opts = {0};
    bool handled = false;
    syslog(LOG_INFO, "OS2121 installer question %s (%s)", q->tag, type);
    if (!strcmp(type, "text")) {
        char *description = q_get_description(fe, q);
        publish("working", description);
        free(description);
        return frontend_qdb_set(fe->qdb, q, NULL) != 0;
    }
    if (!strcmp(type, "select")) {
        if (!load_options(fe, q, &opts))
            goto end;
    } else if (strcmp(type, "boolean") && strcmp(type, "string") &&
               strcmp(type, "password") && strcmp(type, "note") && strcmp(type, "error")) {
        goto end;
    }
    static unsigned long serial = 0;
    char token[80];
    snprintf(token, sizeof(token), "%ld-%lu", (long)getpid(), ++serial);
    unlink(STATE "answer");
    if (!save_question(fe, q, token, &opts))
        goto end;
    publish("question", token);
    while (access(STATE "fallback", F_OK) != 0) {
        enum reply_state result = save_reply(fe, q, token, &opts);
        if (result != no_reply) {
            handled = result == committed_reply;
            /* If the backend cannot save this reply, open the native form.
             * The UI has already submitted it and cannot send a second one. */
            break;
        }
        usleep(100000);
    }
end:
    unlink(STATE "question");
    unlink(STATE "question.new");
    unlink(STATE "answer");
    release_options(&opts);
    return handled;
}
