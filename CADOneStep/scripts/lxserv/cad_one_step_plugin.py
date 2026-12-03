"""Native command registration for CAD One Step. AGPL-3.0-or-later."""
import os
import sys
import lx
import lxu.command

folder = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if folder not in sys.path:
    sys.path.insert(0, folder)
import cad_one_step
_busy = False


def notice(title, message):
    lx.out(title + ': ' + str(message))
    if not lx.eval('query platformservice isheadless ?'):
        lx.eval('dialog.setup info')
        lx.eval('dialog.title ' + cad_one_step.quote(title))
        clean = str(message).replace('{', '(').replace('}', ')').replace('\n', ' ').replace('\r', ' ')
        lx.eval('dialog.msg ' + cad_one_step.quote(clean))
        lx.eval('dialog.open')


class ImportCAD(lxu.command.BasicCommand):
    def __init__(self):
        super(ImportCAD, self).__init__()
        self.dyna_Add('filename', lx.symbol.sTYPE_STRING)
        self.basic_SetFlags(0, lx.symbol.fCMDARG_OPTIONAL)

    def cmd_Flags(self):
        return lx.symbol.fCMD_MODEL | lx.symbol.fCMD_UNDO

    def basic_Enable(self, msg):
        return not _busy

    def basic_Execute(self, msg, flags):
        global _busy
        if self.dyna_IsSet(0):
            filename = self.dyna_String(0)
        else:
            try:
                filename = cad_one_step.choose_file()
            except RuntimeError:
                return
        _busy = True
        try:
            result = cad_one_step.import_cad(filename)
            notice('CAD Import Complete', '{meshes} editable meshes; {quads} quads, {ngons} n-gons. No CAD source items.'.format(**result))
        except cad_one_step.ImportCancelled:
            msg.SetCode(lx.result.ABORT)
        except Exception as error:
            notice('CAD Import Incomplete', error)
            msg.SetCode(lx.result.FAILED)
        finally:
            _busy = False


class OpenPanel(lxu.command.BasicCommand):
    def cmd_Flags(self):
        return lx.symbol.fCMD_UI

    def basic_Execute(self, msg, flags):
        cad_one_step.initialize()
        lx.eval('attr.formPopover {cadOneStep.main:sheet} pin:true')


lx.bless(ImportCAD, 'cadOneStep.import')
lx.bless(OpenPanel, 'cadOneStep.open')
