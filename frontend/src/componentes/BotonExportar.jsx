import { useState } from 'react'
import { descargar } from '../api'
import { Aviso } from './Formulario'

// Botón que descarga un Excel del servidor con los filtros que se le pasen.
// Los errores (sin permiso, sesión caducada...) se muestran junto al botón.
export function BotonExportar({ ruta, params, texto, nombrePorDefecto }) {
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState(null)

  async function exportar() {
    setEnviando(true)
    setError(null)
    try {
      await descargar(ruta, { params, nombrePorDefecto })
    } catch (err) {
      setError(err.message)
    } finally {
      setEnviando(false)
    }
  }

  return (
    <>
      <button type="button" className="boton boton--secundario" onClick={exportar} disabled={enviando}>
        {enviando ? 'Generando…' : texto}
      </button>
      <Aviso mensajes={error} />
    </>
  )
}
