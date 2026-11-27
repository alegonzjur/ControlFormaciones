import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { Buscador } from '../componentes/Buscador'
import { BotonExportar } from '../componentes/BotonExportar'
import { Aviso } from '../componentes/Formulario'
import { Modal } from '../componentes/Modal'
import { Paginacion } from '../componentes/Paginacion'
import { CursoForm } from '../formularios/CursoForm'
import { useSesion } from '../sesion/contexto'
import { useApi } from '../utilidades'

// Pestaña "Cursos": búsqueda en el catálogo y nº de empleados de cada curso.
export function Cursos() {
  const { usuario } = useSesion()
  const navegar = useNavigate()
  const [params, setParams] = useSearchParams()
  const [creando, setCreando] = useState(false)

  const q = params.get('q') ?? ''
  const modalidad = params.get('modalidad') ?? ''
  const pagina = Number(params.get('pagina')) || 1
  const modalidades = useApi('/modalidades/')
  const { datos, error, cargando } = useApi('/cursos/', {
    search: q,
    modalidad,
    page: pagina > 1 ? pagina : undefined,
  })

  function actualizar(cambios) {
    const nuevos = new URLSearchParams(params)
    for (const [clave, valor] of Object.entries(cambios)) {
      if (valor) nuevos.set(clave, valor)
      else nuevos.delete(clave)
    }
    if (!('pagina' in cambios)) nuevos.delete('pagina')
    setParams(nuevos, { replace: true })
  }

  return (
    <>
      <div className="encabezado">
        <h1>Cursos</h1>
        <div className="encabezado__acciones">
          <BotonExportar
            ruta="/formaciones/exportar/"
            params={{ curso: q, modalidad }}
            texto="Exportar formaciones"
            nombrePorDefecto="formaciones.xlsx"
          />
          {usuario.puede_editar && (
            <button type="button" className="boton boton--primario" onClick={() => setCreando(true)}>
              Nuevo curso
            </button>
          )}
        </div>
      </div>

      <Buscador
        etiqueta="Buscar curso"
        placeholder="Nombre del curso"
        valorInicial={q}
        onBuscar={(texto) => actualizar({ q: texto })}
        total={datos?.count}
        cargando={cargando}
        singular="curso"
      />

      <div className="filtro-selector">
        <label htmlFor="filtro-modalidad">Modalidad</label>
        <select
          id="filtro-modalidad"
          value={modalidad}
          onChange={(e) => actualizar({ modalidad: e.target.value })}
        >
          <option value="">Todas las modalidades</option>
          <option value="sin">Sin modalidad</option>
          {modalidades.datos?.map((m) => (
            <option key={m.id} value={m.id}>{m.nombre}</option>
          ))}
        </select>
      </div>

      <Aviso mensajes={error?.message} />

      {datos && datos.results.length === 0 && (
        <p className="vacio">
          {q || modalidad
            ? 'Ningún curso coincide con la búsqueda o el filtro. Prueba con una sola palabra del nombre o quita el filtro.'
            : 'Todavía no hay cursos en el catálogo.'}
        </p>
      )}

      {datos && datos.results.length > 0 && (
        <div className={`tabla-contenedor${cargando ? ' tabla-contenedor--cargando' : ''}`}>
          <table className="tabla tabla--navegable">
            <thead>
              <tr>
                <th scope="col">Curso</th>
                <th scope="col">Modalidad</th>
                <th scope="col" className="num">Empleados</th>
              </tr>
            </thead>
            <tbody>
              {datos.results.map((c) => (
                <tr
                  key={c.id}
                  onClick={(ev) => {
                    if (!ev.target.closest('a')) navegar(`/cursos/${c.id}`)
                  }}
                >
                  <td>
                    <Link to={`/cursos/${c.id}`} className="tabla__principal">{c.nombre}</Link>
                  </td>
                  <td>{c.modalidad_nombre ?? '—'}</td>
                  <td className="num">{c.num_empleados}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {datos && (
        <Paginacion total={datos.count} pagina={pagina} onCambiar={(p) => actualizar({ pagina: p > 1 ? String(p) : '' })} />
      )}

      <Modal titulo="Nuevo curso" abierto={creando} onCerrar={() => setCreando(false)}>
        <CursoForm onGuardado={(nuevo) => navegar(`/cursos/${nuevo.id}`)} onCancelar={() => setCreando(false)} />
      </Modal>
    </>
  )
}