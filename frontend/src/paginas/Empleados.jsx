import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { Buscador } from '../componentes/Buscador'
import { BotonExportar } from '../componentes/BotonExportar'
import { Aviso } from '../componentes/Formulario'
import { Modal } from '../componentes/Modal'
import { Paginacion } from '../componentes/Paginacion'
import { Situacion } from '../componentes/Situacion'
import { EmpleadoForm } from '../formularios/EmpleadoForm'
import { useSesion } from '../sesion/contexto'
import { formatearFecha, formatearHoras, useApi } from '../utilidades'

const GRUPOS = ['PAS', 'PDI']

const FILTROS = [
  { valor: '', texto: 'Todos' },
  { valor: 'activos', texto: 'Activos' },
  { valor: 'baja', texto: 'De baja' },
]

// Pestaña "Empleados": búsqueda + resumen de cada empleado.
// La búsqueda, el filtro y la página viven en la URL (?q=&situacion=&pagina=),
// así que al volver atrás desde una ficha se conservan.
export function Empleados() {
  const { usuario } = useSesion()
  const navegar = useNavigate()
  const [params, setParams] = useSearchParams()
  const [creando, setCreando] = useState(false)

  const q = params.get('q') ?? ''
  const situacion = params.get('situacion') ?? ''
  const grupo = params.get('grupo') ?? ''
  const sede = params.get('sede') ?? ''
  const contrato = params.get('contrato') ?? ''
  const antiguedadDesde = params.get('antiguedad_desde') ?? ''
  const pagina = Number(params.get('pagina')) || 1

  const estadoActivo = { activos: 'true', baja: 'false' }[situacion]
  // Mismos filtros para el listado y para los dos Excel
  const filtros = {
    activo: estadoActivo,
    grupo,
    sede,
    contrato,
    antiguedad_desde: antiguedadDesde,
  }
  const hayFiltros = Boolean(situacion || grupo || sede || contrato || antiguedadDesde)

  const sedes = useApi('/sedes/')
  const contratos = useApi('/contratos/')
  const { datos, error, cargando } = useApi('/empleados/', {
    search: q,
    ...filtros,
    page: pagina > 1 ? pagina : undefined,
  })

  function actualizar(cambios) {
    const nuevos = new URLSearchParams(params)
    for (const [clave, valor] of Object.entries(cambios)) {
      if (valor) nuevos.set(clave, valor)
      else nuevos.delete(clave)
    }
    if (!('pagina' in cambios)) nuevos.delete('pagina') // filtro nuevo -> página 1
    setParams(nuevos, { replace: true })
  }

  return (
    <>
      <div className="encabezado">
        <h1>Empleados</h1>
        <div className="encabezado__acciones">
          <BotonExportar
            ruta="/formaciones/exportar/"
            params={{ empleado: q, ...filtros }}
            texto="Exportar formaciones"
            nombrePorDefecto="formaciones.xlsx"
          />
          <BotonExportar
            ruta="/empleados/exportar/"
            params={{ search: q, ...filtros }}
            texto="Exportar empleados"
            nombrePorDefecto="empleados.xlsx"
          />
          {usuario.puede_editar && (
            <button type="button" className="boton boton--primario" onClick={() => setCreando(true)}>
              Nuevo empleado
            </button>
          )}
        </div>
      </div>

      <Buscador
        etiqueta="Buscar empleado"
        placeholder="Nombre, apellidos o nº de empleado"
        valorInicial={q}
        onBuscar={(texto) => actualizar({ q: texto })}
        total={datos?.count}
        cargando={cargando}
        singular="empleado"
      />

      <div className="filtros" role="group" aria-label="Situación">
        {FILTROS.map((f) => (
          <button
            key={f.valor}
            type="button"
            className="filtro"
            aria-pressed={situacion === f.valor}
            onClick={() => actualizar({ situacion: f.valor })}
          >
            {f.texto}
          </button>
        ))}
      </div>

      <div className="filtros-selectores">
        <div className="filtro-selector">
          <label htmlFor="filtro-grupo">Grupo</label>
          <select id="filtro-grupo" value={grupo} onChange={(e) => actualizar({ grupo: e.target.value })}>
            <option value="">Todos</option>
            {GRUPOS.map((g) => (
              <option key={g} value={g}>{g}</option>
            ))}
          </select>
        </div>
        <div className="filtro-selector">
          <label htmlFor="filtro-sede">Sede</label>
          <select id="filtro-sede" value={sede} onChange={(e) => actualizar({ sede: e.target.value })}>
            <option value="">Todas</option>
            {sedes.datos?.map((s) => (
              <option key={s.id} value={s.id}>{s.nombre}</option>
            ))}
          </select>
        </div>
        <div className="filtro-selector">
          <label htmlFor="filtro-contrato">Contrato</label>
          <select id="filtro-contrato" value={contrato} onChange={(e) => actualizar({ contrato: e.target.value })}>
            <option value="">Todos</option>
            <option value="sin">Sin contrato</option>
            {contratos.datos?.map((c) => (
              <option key={c.id} value={c.id}>{c.nombre}</option>
            ))}
          </select>
        </div>
        <div className="filtro-selector">
          <label htmlFor="filtro-antiguedad">Antigüedad desde</label>
          <input
            id="filtro-antiguedad"
            type="date"
            value={antiguedadDesde}
            onChange={(e) => actualizar({ antiguedad_desde: e.target.value })}
          />
        </div>
        {hayFiltros && (
          <button
            type="button"
            className="boton"
            onClick={() => setParams(q ? { q } : {}, { replace: true })}
          >
            Quitar filtros
          </button>
        )}
      </div>

      <Aviso mensajes={error?.message} />

      {datos && datos.results.length === 0 && (
        <p className="vacio">
          {q
            ? `Ningún empleado coincide con «${q}» y los filtros aplicados. Prueba con un solo apellido o con el nº de empleado.`
            : hayFiltros
              ? 'Ningún empleado cumple los filtros aplicados.'
              : 'Todavía no hay empleados.'}
        </p>
      )}

      {datos && datos.results.length > 0 && (
        <div className={`tabla-contenedor${cargando ? ' tabla-contenedor--cargando' : ''}`}>
          <table className="tabla tabla--navegable">
            <thead>
              <tr>
                <th scope="col">Empleado</th>
                <th scope="col" className="opcional">Grupo</th>
                <th scope="col" className="opcional">Sede</th>
                <th scope="col" className="opcional">Contrato</th>
                <th scope="col" className="opcional">Antigüedad</th>
                <th scope="col" className="num">Cursos</th>
                <th scope="col" className="num">Horas</th>
                <th scope="col">Situación</th>
              </tr>
            </thead>
            <tbody>
              {datos.results.map((e) => (
                <tr
                  key={e.id}
                  onClick={(ev) => {
                    if (!ev.target.closest('a')) navegar(`/empleados/${e.id}`)
                  }}
                >
                  <td>
                    <Link to={`/empleados/${e.id}`} className="tabla__principal">
                      {e.nombre_completo}
                    </Link>
                    {e.num_empleado && <span className="tabla__secundario">Nº {e.num_empleado}</span>}
                  </td>
                  <td className="opcional">{e.grupo_profesional}</td>
                  <td className="opcional">{e.sede}</td>
                  <td className="opcional">{e.contrato ?? '—'}</td>
                  <td className="opcional">{formatearFecha(e.fecha_antiguedad)}</td>
                  <td className="num">{e.num_cursos}</td>
                  <td className="num">{formatearHoras(e.total_horas)}</td>
                  <td><Situacion activo={e.activo} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {datos && (
        <Paginacion total={datos.count} pagina={pagina} onCambiar={(p) => actualizar({ pagina: p > 1 ? String(p) : '' })} />
      )}

      <Modal titulo="Nuevo empleado" abierto={creando} onCerrar={() => setCreando(false)} ancho="ancho">
        <EmpleadoForm
          onGuardado={(nuevo) => navegar(`/empleados/${nuevo.id}`)}
          onCancelar={() => setCreando(false)}
        />
      </Modal>
    </>
  )
}