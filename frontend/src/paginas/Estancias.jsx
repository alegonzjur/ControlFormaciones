import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { Buscador } from '../componentes/Buscador'
import { Aviso } from '../componentes/Formulario'
import { Modal } from '../componentes/Modal'
import { Paginacion } from '../componentes/Paginacion'
import { ConfirmarEliminar } from '../formularios/ConfirmarEliminar'
import { EstanciaForm } from '../formularios/EstanciaForm'
import { useSesion } from '../sesion/contexto'
import { formatearFecha, useApi } from '../utilidades'

// Pestaña "Estancias": quién ha pasado por qué institución y servicio.
// La búsqueda y la página viven en la URL (?q=&pagina=), como en Empleados.
export function Estancias() {
  const { usuario } = useSesion()
  const navegar = useNavigate()
  const [params, setParams] = useSearchParams()
  // Ventana abierta: { tipo: 'estancia' | 'quitar', estancia? }
  const [ventana, setVentana] = useState(null)
  const cerrar = () => setVentana(null)

  const q = params.get('q') ?? ''
  const pagina = Number(params.get('pagina')) || 1

  const { datos, error, cargando, recargar } = useApi('/estancias/', {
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

  const quitando = ventana?.tipo === 'quitar' ? ventana.estancia : null

  return (
    <>
      <div className="encabezado">
        <h1>Estancias</h1>
        {usuario.puede_editar && (
          <div className="encabezado__acciones">
            <button type="button" className="boton boton--primario" onClick={() => setVentana({ tipo: 'estancia' })}>
              Añadir estancia
            </button>
          </div>
        )}
      </div>

      <Buscador
        etiqueta="Buscar estancia"
        placeholder="Empleado, institución o servicio"
        valorInicial={q}
        onBuscar={(texto) => actualizar({ q: texto })}
        total={datos?.count}
        cargando={cargando}
        singular="estancia"
      />

      <Aviso mensajes={error?.message} />

      {datos && datos.results.length === 0 && (
        <p className="vacio">
          {q
            ? `Ninguna estancia coincide con «${q}». Prueba con un apellido, una institución o un servicio.`
            : 'Todavía no hay estancias registradas.'}
        </p>
      )}

      {datos && datos.results.length > 0 && (
        <div className={`tabla-contenedor${cargando ? ' tabla-contenedor--cargando' : ''}`}>
          <table className="tabla tabla--navegable">
            <thead>
              <tr>
                <th scope="col">Empleado</th>
                <th scope="col">Institución</th>
                <th scope="col">Servicio</th>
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
                  <td>{e.institucion_nombre}</td>
                  <td>{e.servicio_nombre}</td>
                  <td>{formatearFecha(e.fecha_inicio)}</td>
                  <td>{e.fecha_fin ? formatearFecha(e.fecha_fin) : 'En curso'}</td>
                  {usuario.puede_editar && (
                    <td className="acciones">
                      <button
                        type="button"
                        className="boton-enlace"
                        onClick={() => setVentana({ tipo: 'estancia', estancia: e })}
                        aria-label={`Editar la estancia de ${e.empleado_nombre} en ${e.institucion_nombre}`}
                      >
                        Editar
                      </button>
                      <button
                        type="button"
                        className="boton-enlace boton-enlace--peligro"
                        onClick={() => setVentana({ tipo: 'quitar', estancia: e })}
                        aria-label={`Quitar la estancia de ${e.empleado_nombre} en ${e.institucion_nombre}`}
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
        titulo={ventana?.estancia ? 'Editar estancia' : 'Añadir estancia'}
        abierto={ventana?.tipo === 'estancia'}
        onCerrar={cerrar}
      >
        <EstanciaForm estancia={ventana?.estancia} onGuardado={guardadoYRecargar} onCancelar={cerrar} />
      </Modal>

      <Modal titulo="Quitar estancia" abierto={ventana?.tipo === 'quitar'} onCerrar={cerrar}>
        {quitando && (
          <ConfirmarEliminar
            ruta={`/estancias/${quitando.id}/`}
            mensaje={`Se quitará la estancia de ${quitando.empleado_nombre} en «${quitando.servicio_nombre}» (${quitando.institucion_nombre}).`}
            textoBoton="Quitar estancia"
            onEliminado={guardadoYRecargar}
            onCancelar={cerrar}
          />
        )}
      </Modal>
    </>
  )
}
