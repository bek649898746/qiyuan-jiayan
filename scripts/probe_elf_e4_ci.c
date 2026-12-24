#include "lprefix.h"
#include <stdio.h>
#include "lua.h"
#include "lobject.h"
#include "lstate.h"
#include "ldebug.h"

int probe(CallInfo *ci) {
  return (int)(ci->u.l.savedpc - ci_func(ci)->p->code);
}

int probe2(CallInfo *ci) {
  LClosure *c = ci_func(ci);
  return (int)(ci->u.l.savedpc - c->p->code);
}
