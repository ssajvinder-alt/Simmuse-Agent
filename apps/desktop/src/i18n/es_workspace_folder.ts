import type { Translations } from './types'

export const esWorkspaceFolder: Translations['workspaceFolder'] = {
  title: '¿Dónde debe guardar Saju Rai tu trabajo?',
  text: 'Las conversaciones nuevas empiezan en esta carpeta y los archivos que Saju Rai crea para ti se guardan aquí. Ahora mismo usa tu carpeta personal.',
  choose: 'Elegir una carpeta…',
  notNow: 'Ahora no',
  dialogTitle: 'Elige tu carpeta de Saju Rai',
  savedTitle: 'Carpeta guardada',
  savedMessage: path => `Saju Rai guardará tu trabajo en ${path}. Se aplica a las conversaciones nuevas.`,
  failedSave: 'No se pudo guardar la carpeta'
}
