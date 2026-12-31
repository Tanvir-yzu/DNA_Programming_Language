#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#include <assert.h>
static int64_t read_byte(void){return getchar();}
static void write_byte(int64_t v){if(v<0||v>255||putchar((int)v)<0)abort();}
static void write_text(const char*s){if(fputs(s,stdout)<0)abort();}
static void dna_print_int(int64_t v){printf("%lld\n",(long long)v);}
#define print(v) _Generic((v), char*: puts, const char*: puts, default: dna_print_int)(v)
/* DNA bootstrap translation */




int64_t  word_start(int64_t c   )    {
    return (c >= 65 && c <= 90) || (c >= 97 && c <= 122) || c == 95;
}
int64_t  word_char(int64_t c   )    {
    return word_start(c) || (c >= 48 && c <= 57);
}
int64_t  emit_word(int64_t code   , int64_t n   )    {
    int64_t power = 1;
    int64_t j = 1;
    while (j < n) {
        power = power * 128;
        j = j + 1;
    }
    int64_t value = code;
    while (power >= 1) {
        write_byte(value / power);
        value = value % power;
        power = power / 128;
    }
    return 0;
}
int64_t  dna_main()    {
    write_text("#include <stdint.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <stdbool.h>\n#include <assert.h>\n");
    write_text("static int64_t read_byte(void){return getchar();}\n");
    write_text("static void write_byte(int64_t v){if(v<0||v>255||putchar((int)v)<0)abort();}\n");
    write_text("static void write_text(const char*s){if(fputs(s,stdout)<0)abort();}\n");
    write_text("static void dna_print_int(int64_t v){printf(\"%lld\\n\",(long long)v);}\n");
    write_text("#define print(v) _Generic((v), char*: puts, const char*: puts, default: dna_print_int)(v)\n");
    write_text("/* DNA bootstrap translation */\n");
    int64_t c = read_byte();
    int64_t header = 0;
    int64_t annotation = false;
    int64_t valid = true;
    int64_t first_word = true;
    int64_t script = false;
    int64_t depth = 0;
    while (c >= 0 && valid) {
        if (c == 35 && (first_word || script)) {
            while (c >= 0 && c != 10) { c = read_byte(); }
            if (c < 0) { c = 10; }
        }
        if (word_start(c)) {
            int64_t code = 0;
            int64_t count = 0;
            int64_t streamed = false;
            while (word_char(c)) {
                if (count < 7) {
                    code = code * 128 + c;
                    count = count + 1;
                } else {
                    if (!streamed) {
                        if (header == 3) {
                            write_text("int64_t ");
                            header = 4;
                        }
                        if (header == 1) { header = 2; }
                        emit_word(code,count);
                        streamed = true;
                    }
                    write_byte(c);
                }
                c = read_byte();
            }
            if (first_word) {
                first_word = false;
                int64_t print_code = 30305580916;
                if (code == print_code) {
                    script = true;
                    write_text("int64_t dna_main(void){\n");
                }
            }
            if (!streamed) {
                if (annotation) {
                    if (code != 1210228 && code != 140244972) { valid = false; }
                    annotation = false;
                } else {
                    if (header == 5 || header == 8) {
                        if (code != 1210228 && code != 140244972) { valid = false; }
                        if (header == 5) { header = 6; } else { header = 0; }
                        write_text(" ");
                    } else {
                        if (code == 13166 && header == 0) {
                            write_text("int64_t ");
                            header = 1;
                        } else {
                            if (header == 3) {
                                write_text("int64_t ");
                                header = 4;
                            }
                            if (header == 1) { header = 2; }
                            if (code == 1945842 || code == 1782516) {
                                write_text("int64_t");
                            } else {
                                if (code == 230192366) {
                                    write_text("dna_main");
                                } else {
                                    emit_word(code,count);
                                }
                            }
                        }
                    }
                }
            }
        } else {
            if (c == 34) {
                write_byte(c);
                c = read_byte();
                int64_t closed = false;
                while (c >= 0 && !closed) {
                    write_byte(c);
                    if (c == 92) {
                        c = read_byte();
                        if (c < 0) { valid = false; } else { write_byte(c); }
                    } else {
                        if (c == 34) { closed = true; }
                    }
                    c = read_byte();
                }
                if (!closed) { valid = false; }
            } else {
                if (c == 47) {
                    c = read_byte();
                    if (c == 47) {
                        while (c >= 0 && c != 10) { c = read_byte(); }
                        write_text("\n");
                    } else {
                        write_text("/");
                    }
                } else {
                    if (c == 40 && header == 2) {
                        write_byte(c);
                        header = 3;
                        c = read_byte();
                    } else {
                        if (c == 58) {
                            if (header == 4) { header = 5; } else { annotation = true; }
                            write_text(" ");
                            c = read_byte();
                        } else {
                            if (c == 44 && header == 6) {
                                write_byte(c);
                                header = 3;
                                c = read_byte();
                            } else {
                                if (c == 41 && (header == 3 || header == 6)) {
                                    write_byte(c);
                                    header = 7;
                                    c = read_byte();
                                } else {
                                    if (c == 45 && header == 7) {
                                        c = read_byte();
                                        if (c == 62) {
                                            header = 8;
                                            c = read_byte();
                                        } else { valid = false; }
                                    } else {
                                        

                                        if (c == 35 || c == 0 || c > 127) {
                                            valid = false;
                                        } else {
                                            write_byte(c);
                                            if (script) {
                                                if (c == 40) { depth = depth + 1; }
                                                if (c == 41) {
                                                    depth = depth - 1;
                                                    if (depth == 0) { write_text(";"); }
                                                }
                                            }
                                            c = read_byte();
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    if (!valid || header != 0 || annotation || depth != 0) { return 1; }
    if (script) { write_text("\nreturn 0;\n}\n"); }
    write_text("\nint main(void){return (int)dna_main();}\n");
    return 0;
}

int main(void){return (int)dna_main();}
