import { useState } from 'react'
import { api } from '../api'
import { Aviso, BotonesFormulario, Campo } from '../componentes/Formulario'
import { erroresDeApi, useApi } from '../utilidades'

// Alta (sin `curso`) o edición (con `curso`) de un curso del catálogo.
export function CursoForm({ curso, onGuardado, onCancelar }) {
  const [nombre, setNombre] = useState(curso?.nombre ?? '')
  const [modalidad, setModalidad] = useState(curso?.modalidad ? String(curso.modalidad) : '')
  const [error, setError] = useState(null)
  const [enviando, setEnviando] = useState(false)
  const modalidades = useApi('/modalidades/')
  const { campos, generales } = erroresDeApi(error)

  // Alta de una modalidad nueva sin salir del formulario
  const [creando, setCreando] = useState(false)
  const [nuevaModalidad, setNuevaModalidad] = useState('')
  const [errorNueva, setErrorNueva] = useState(null)
  const [guardandoNueva, setGuardandoNueva] = useState(false)

  async function crearModalidad() {
    setGuardandoNueva(true)
    setErrorNueva(null)
    try {
      const creada = await api('/modalidades/', { method: 'POST', body: { nombre: nuevaModalidad } })
      modalidades.recargar()
      setModalidad(String(creada.id))
      setCreando(false)
      setNuevaModalidad('')
    } catch (err) {
      setErrorNueva(erroresDeApi(err))
    } finally {
      setGuardandoNueva(false)
    }
  }

  function alPulsarTecla(e) {
    if (e.key === 'Enter') {
      e.preventDefault() // Enter crea la modalidad, no envía el curso
      crearModalidad()
    } else if (e.key === 'Escape') {
      e.stopPropagation() // Esc cierra el cuadro de modalidad, no la ventana modal
      setCreando(false)
    }
  }

  async function enviar(e) {
    e.preventDefault()
    setEnviando(true)
    setError(null)
    const datos = { nombre, modalidad: modalidad || null }
    try {
      const guardado = curso
        ? await api(`/cursos/${curso.id}/`, { method: 'PATCH', body: datos })
        : await api('/cursos/', { method: 'POST', body: datos })
      onGuardado(guardado)
    } catch (err) {
      setError(err)
      setEnviando(false)
    }
  }

  const textoNueva = errorNueva ? [...errorNueva.generales, ...Object.values(errorNueva.campos)].join(' ') : undefined

  return (
    <form className="formulario" onSubmit={enviar} noValidate>
      <Aviso mensajes={generales} />
      <Campo
        etiqueta="Nombre del curso"
        error={campos.nombre}
        ayuda="Sin el nivel: el nivel se indica al asignar el curso a cada empleado."
      >
        {(p) => (
          <input {...p} value={nombre} onChange={(e) => setNombre(e.target.value)} autoFocus />
        )}
      </Campo>

      <Campo etiqueta="Modalidad" error={campos.modalidad}>
        {(p) => (
          <div className="campo__con-boton">
            <select {...p} value={modalidad} onChange={(e) => setModalidad(e.target.value)}>
              <option value="">Seleccione modalidad</option>
              {modalidades.datos?.map((m) => (
                <option key={m.id} value={m.id}>{m.nombre}</option>
              ))}
            </select>
            <button
              type="button"
              className="boton boton--secundario"
              onClick={() => setCreando((c) => !c)}
              aria-expanded={creando}
              title="Crear una modalidad nueva"
            >
              + Nueva
            </button>
          </div>
        )}
      </Campo>

      {creando && (
        <Campo etiqueta="Nombre de la nueva modalidad" error={textoNueva}>
          {(p) => (
            <div className="campo__con-boton">
              <input
                {...p}
                value={nuevaModalidad}
                onChange={(e) => setNuevaModalidad(e.target.value)}
                onKeyDown={alPulsarTecla}
                maxLength={100}
                autoFocus
              />
              <button
                type="button"
                className="boton boton--primario"
                onClick={crearModalidad}
                disabled={guardandoNueva}
              >
                {guardandoNueva ? 'Creando…' : 'Crear'}
              </button>
            </div>
          )}
        </Campo>
      )}

      <BotonesFormulario
        enviando={enviando}
        textoEnviar={curso ? 'Guardar cambios' : 'Crear curso'}
        onCancelar={onCancelar}
      />
    </form>
  )
}
