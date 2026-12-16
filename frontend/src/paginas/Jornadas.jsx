import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { Buscador } from '../componentes/Buscador'
import { Aviso } from '../componentes/Formulario'
import { Modal } from '../componentes/Modal'
import { Paginacion } from '../componentes/Paginacion'
import { ConfirmarEliminar } from '../formularios/ConfirmarEliminar'
import { AsistenciaForm } from '../formularios/AsistenciaForm'
import { useSesion } from '../sesion/contexto'
import { formatearFecha, useApi } from '../utilidades'

// Pestaña "Jornadas y Congresos": a qué eventos ha asistido cada empleado.
// La búsqueda y la página viven en la URL (?q=&pagina=), como en Empleados.
export function Jornadas() {
  const { usuario } = useSesion()
  const navegar = useNavigate()
  const [params, setParams] = useSearchParams()
  // Ventana abierta: { tipo: 'asistencia' | 'quitar', asistencia? }
  const [ventana, setVentana] = useState(null)
  const cerrar = () => setVentana(null)

  const q = params.get('q') ?? ''
  const pagina = Number(params.get('pagina')) || 1

  const { datos, error, cargando, recargar } = useApi('/asistencias/', {
    search: q,
    page: pagina > 1 ? pagina : undefined,
  })

  function actualizar(cambios) {
    const nuevos = new URLSearchParams(params)
    for (const [clave, valor] of Object.entries(cambios)) {
      if (valor) nuevos.set(clave, valor)
      else nuevos.delete(clave)
    }
    if (!('pagina' in cambios)) nuevos.delete('pagina') // búsqueda nueva -> página 1
    setParams(nuevos, { replace: true })
  }

  function guardadoYRecargar() {
    cerrar()
    recargar()
  }

  const quitando = ventana?.tipo === 'quitar' ? ventana.asistencia : null

  return (
    <>
      <div className="encabezado">
        <h1>Jornadas y Congresos</h1>
        {usuario.puede_editar && (
          <div className="encabezado__acciones">
            <button type="button" className="boton boton--primario" onClick={() => setVentana({ tipo: 'asistencia' })}>
              Añadir jornada o congreso
            </button>
          </div>
        )}
      </div>

      <Buscador
        etiqueta="Buscar jornada o congreso"
        placeholder="Empleado o evento"
        valorInicial={q}
        onBuscar={(texto) => actualizar({ q: texto })}
        total={datos?.count}
        cargando={cargando}
        singular="asistencia"
      />

      <Aviso mensajes={error?.message} />

      {datos && datos.results.length === 0 && (
        <p className="vacio">
          {q
            ? `Ninguna asistencia coincide con «${q}». Prueba con un apellido o con el nombre del evento.`
            : 'Todavía no hay jornadas ni congresos registrados.'}
        </p>
      )}

      {datos && datos.results.length > 0 && (
        <div className={`tabla-contenedor${cargando ? ' tabla-contenedor--cargando' : ''}`}>
          <table className="tabla tabla--navegable">
            <thead>
              <tr>
                <th scope="col">Empleado</th>
                <th scope="col">Evento</th>
                <th scope="col">Inicio</th>
                <th scope="col">Fin</th>
                {usuario.puede_editar && <th scope="col"><span className="oculto-visual">Acciones</span></th>}
              </tr>
            </thead>
            <tbody>
              {datos.results.map((e) => (
                <tr
                  key={e.id}
                  onClick={(ev) => {
                    if (!ev.target.closest('a, button')) navegar(`/empleados/${e.empleado}`)
                  }}
                >
                  <td>
                    <Link to={`/empleados/${e.empleado}`} className="tabla__principal">
                      {e.empleado_nombre}
                    </Link>
                    {!e.empleado_activo && <span className="tabla__secundario">De baja</span>}
                  </td>
                  <td>{e.evento_nombre}</td>
                  <td>{formatearFecha(e.fecha_inicio)}</td>
                  <td>{e.fecha_fin ? formatearFecha(e.fecha_fin) : 'En curso'}</td>
                  {usuario.puede_editar && (
                    <td className="acciones">
                      <button
                        type="button"
                        className="boton-enlace"
                        onClick={() => setVentana({ tipo: 'asistencia', asistencia: e })}
                        aria-label={`Editar la asistencia de ${e.empleado_nombre} a ${e.evento_nombre}`}
                      >
                        Editar
                      </button>
                      <button
                        type="button"
                        className="boton-enlace boton-enlace--peligro"
                        onClick={() => setVentana({ tipo: 'quitar', asistencia: e })}
                        aria-label={`Quitar la asistencia de ${e.empleado_nombre} a ${e.evento_nombre}`}
                      >
                        Quitar
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {datos && (
        <Paginacion total={datos.count} pagina={pagina} onCambiar={(p) => actualizar({ pagina: p > 1 ? String(p) : '' })} />
      )}

      <Modal
        titulo={ventana?.asistencia ? 'Editar asistencia' : 'Añadir jornada o congreso'}
        abierto={ventana?.tipo === 'asistencia'}
        onCerrar={cerrar}
      >
        <AsistenciaForm asistencia={ventana?.asistencia} onGuardado={guardadoYRecargar} onCancelar={cerrar} />
      </Modal>

      <Modal titulo="Quitar asistencia" abierto={ventana?.tipo === 'quitar'} onCerrar={cerrar}>
        {quitando && (
          <ConfirmarEliminar
            ruta={`/asistencias/${quitando.id}/`}
            mensaje={`Se quitará la asistencia de ${quitando.empleado_nombre} a «${quitando.evento_nombre}».`}
            textoBoton="Quitar asistencia"
            onEliminado={guardadoYRecargar}
            onCancelar={cerrar}
          />
        )}
      </Modal>
    </>
  )
}
