import { useState } from 'react'
import { api } from '../api'
import { Autocompletar } from '../componentes/Autocompletar'
import { Aviso, BotonesFormulario, Campo } from '../componentes/Formulario'
import { Modal } from '../componentes/Modal'
import { erroresDeApi } from '../utilidades'
import { EmpleadoForm } from './EmpleadoForm'

// Registra (o edita) una estancia de un empleado en un servicio de una institución.
//
// - Desde la ficha del empleado: `empleado` fijo ({ id, etiqueta }).
// - Desde el listado de estancias: sin `empleado`, se busca uno o se crea.
//
// Institución y servicio se buscan o se escriben: si el nombre no existe, se
// envía como `*_nueva` y el servidor lo crea al guardar la estancia.
//
// estancia: registro existente si se está editando
export function EstanciaForm({ empleado, estancia, onGuardado, onCancelar }) {
  const eligeEmpleado = !empleado
  const [empleadoElegido, setEmpleadoElegido] = useState(() =>
    estancia && eligeEmpleado ? { id: estancia.empleado, etiqueta: estancia.empleado_nombre } : null,
  )
  const [institucion, setInstitucion] = useState(() =>
    estancia ? { id: estancia.institucion, etiqueta: estancia.institucion_nombre } : null,
  )
  const [servicio, setServicio] = useState(() =>
    estancia ? { id: estancia.servicio, etiqueta: estancia.servicio_nombre } : null,
  )
  const [valores, setValores] = useState({
    fecha_inicio: estancia?.fecha_inicio ?? '',
    fecha_fin: estancia?.fecha_fin ?? '',
  })
  const [creandoEmpleado, setCreandoEmpleado] = useState(false)
  // Cambia al crear un empleado para que el buscador vuelva a leer su valor
  const [claveEmpleado, setClaveEmpleado] = useState(0)
  const [error, setError] = useState(null)
  const [enviando, setEnviando] = useState(false)
  const { campos, generales } = erroresDeApi(error)

  const cambiar = (campo) => (e) => setValores((v) => ({ ...v, [campo]: e.target.value }))
  const esNuevo = (elegido) => Boolean(elegido) && elegido.id === null

  async function enviar(e) {
    e.preventDefault()
    setEnviando(true)
    setError(null)
    const datos = {
      empleado: eligeEmpleado ? empleadoElegido?.id ?? null : empleado.id,
      institucion: institucion?.id ?? null,
      institucion_nueva: esNuevo(institucion) ? institucion.etiqueta : '',
      servicio: servicio?.id ?? null,
      servicio_nueva: esNuevo(servicio) ? servicio.etiqueta : '',
      fecha_inicio: valores.fecha_inicio || null,
      fecha_fin: valores.fecha_fin || null,
    }
    try {
      const guardada = estancia
        ? await api(`/estancias/${estancia.id}/`, { method: 'PUT', body: datos })
        : await api('/estancias/', { method: 'POST', body: datos })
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

          <Campo etiqueta="Institución" error={campos.institucion}>
            {(p) => (
              <Autocompletar
                {...p}
                ruta="/instituciones/"
                etiquetaDe={(i) => i.nombre}
                valor={institucion}
                onCambiar={setInstitucion}
                permitirNuevo
                placeholder="Escribe para buscar o crear una institución"
              />
            )}
          </Campo>

          <Campo etiqueta="Servicio" error={campos.servicio}>
            {(p) => (
              <Autocompletar
                {...p}
                ruta="/servicios/"
                etiquetaDe={(s) => s.nombre}
                valor={servicio}
                onCambiar={setServicio}
                permitirNuevo
                placeholder="Escribe para buscar o crear un servicio"
              />
            )}
          </Campo>

          <Campo etiqueta="Fecha de inicio" error={campos.fecha_inicio} ancho="medio">
            {(p) => <input {...p} type="date" value={valores.fecha_inicio} onChange={cambiar('fecha_inicio')} />}
          </Campo>
          <Campo
            etiqueta="Fecha de fin"
            error={campos.fecha_fin}
            ayuda="Opcional: déjala vacía si la estancia sigue en curso"
            ancho="medio"
          >
            {(p) => <input {...p} type="date" value={valores.fecha_fin} onChange={cambiar('fecha_fin')} />}
          </Campo>
        </div>

        <BotonesFormulario
          enviando={enviando}
          textoEnviar={estancia ? 'Guardar cambios' : 'Registrar estancia'}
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
