import { useState } from 'react'
import { api } from '../api'
import { Autocompletar } from '../componentes/Autocompletar'
import { Aviso, BotonesFormulario, Campo } from '../componentes/Formulario'
import { Modal } from '../componentes/Modal'
import { erroresDeApi } from '../utilidades'
import { EmpleadoForm } from './EmpleadoForm'

// Registra (o edita) la asistencia de un empleado a una jornada o congreso.
//
// - Desde la ficha del empleado: `empleado` fijo ({ id, etiqueta }).
// - Desde el listado de jornadas: sin `empleado`, se busca uno o se crea.
//
// El evento se busca o se escribe: si el nombre no existe, se envía como
// `evento_nueva` y el servidor lo crea al guardar la asistencia.
//
// asistencia: registro existente si se está editando
export function AsistenciaForm({ empleado, asistencia, onGuardado, onCancelar }) {
  const eligeEmpleado = !empleado
  const [empleadoElegido, setEmpleadoElegido] = useState(() =>
    asistencia && eligeEmpleado ? { id: asistencia.empleado, etiqueta: asistencia.empleado_nombre } : null,
  )
  const [evento, setEvento] = useState(() =>
    asistencia ? { id: asistencia.evento, etiqueta: asistencia.evento_nombre } : null,
  )
  const [valores, setValores] = useState({
    fecha_inicio: asistencia?.fecha_inicio ?? '',
    fecha_fin: asistencia?.fecha_fin ?? '',
  })
  const [creandoEmpleado, setCreandoEmpleado] = useState(false)
  // Cambia al crear un empleado para que el buscador vuelva a leer su valor
  const [claveEmpleado, setClaveEmpleado] = useState(0)
  const [error, setError] = useState(null)
  const [enviando, setEnviando] = useState(false)
  const { campos, generales } = erroresDeApi(error)

  const cambiar = (campo) => (e) => setValores((v) => ({ ...v, [campo]: e.target.value }))

  async function enviar(e) {
    e.preventDefault()
    setEnviando(true)
    setError(null)
    const datos = {
      empleado: eligeEmpleado ? empleadoElegido?.id ?? null : empleado.id,
      evento: evento?.id ?? null,
      evento_nueva: evento && evento.id === null ? evento.etiqueta : '',
      fecha_inicio: valores.fecha_inicio || null,
      fecha_fin: valores.fecha_fin || null,
    }
    try {
      const guardada = asistencia
        ? await api(`/asistencias/${asistencia.id}/`, { method: 'PUT', body: datos })
        : await api('/asistencias/', { method: 'POST', body: datos })
      onGuardado(guardada)
    } catch (err) {
      setError(err)
      setEnviando(false)
    }
  }

  return (
    <>
      <form className="formulario" onSubmit={enviar} noValidate>
        <Aviso mensajes={generales} />
        {!eligeEmpleado && (
          <p className="formulario__contexto">
            Empleado: <strong>{empleado.etiqueta}</strong>
          </p>
        )}

        <div className="formulario__rejilla">
          {eligeEmpleado && (
            <Campo etiqueta="Empleado" error={campos.empleado}>
              {(p) => (
                <>
                  <Autocompletar
                    {...p}
                    key={claveEmpleado}
                    ruta="/empleados/"
                    etiquetaDe={(emp) => emp.nombre_completo}
                    detalleDe={(emp) => [emp.num_empleado, emp.sede, !emp.activo && 'de baja'].filter(Boolean).join(', ')}
                    valor={empleadoElegido}
                    onCambiar={setEmpleadoElegido}
                    placeholder="Escribe nombre, apellidos o nº de empleado"
                  />
                  <button type="button" className="boton-enlace" onClick={() => setCreandoEmpleado(true)}>
                    ¿No está? Crear nuevo empleado
                  </button>
                </>
              )}
            </Campo>
          )}

          <Campo etiqueta="Evento" error={campos.evento}>
            {(p) => (
              <Autocompletar
                {...p}
                ruta="/eventos/"
                etiquetaDe={(ev) => ev.nombre}
                valor={evento}
                onCambiar={setEvento}
                permitirNuevo
                placeholder="Escribe para buscar o crear una jornada o congreso"
              />
            )}
          </Campo>

          <Campo etiqueta="Fecha de inicio" error={campos.fecha_inicio} ancho="medio">
            {(p) => <input {...p} type="date" value={valores.fecha_inicio} onChange={cambiar('fecha_inicio')} />}
          </Campo>
          <Campo
            etiqueta="Fecha de fin"
            error={campos.fecha_fin}
            ayuda="Opcional: déjala vacía si todavía está en curso"
            ancho="medio"
          >
            {(p) => <input {...p} type="date" value={valores.fecha_fin} onChange={cambiar('fecha_fin')} />}
          </Campo>
        </div>

        <BotonesFormulario
          enviando={enviando}
          textoEnviar={asistencia ? 'Guardar cambios' : 'Registrar asistencia'}
          onCancelar={onCancelar}
        />
      </form>

      {/* Fuera del <form>: no se pueden anidar formularios */}
      <Modal
        titulo="Nuevo empleado"
        abierto={creandoEmpleado}
        onCerrar={() => setCreandoEmpleado(false)}
        ancho="ancho"
      >
        <EmpleadoForm
          onGuardado={(nuevo) => {
            setEmpleadoElegido({ id: nuevo.id, etiqueta: nuevo.nombre_completo })
            setClaveEmpleado((k) => k + 1)
            setCreandoEmpleado(false)
          }}
          onCancelar={() => setCreandoEmpleado(false)}
        />
      </Modal>
    </>
  )
}
