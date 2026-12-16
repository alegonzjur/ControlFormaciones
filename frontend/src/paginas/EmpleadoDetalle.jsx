import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { Aviso } from '../componentes/Formulario'
import { Modal } from '../componentes/Modal'
import { Situacion } from '../componentes/Situacion'
import { Volver } from '../componentes/Volver'
import { AsistenciaForm } from '../formularios/AsistenciaForm'
import { ConfirmarEliminar } from '../formularios/ConfirmarEliminar'
import { EmpleadoForm } from '../formularios/EmpleadoForm'
import { EstanciaForm } from '../formularios/EstanciaForm'
import { FormacionForm } from '../formularios/FormacionForm'
import { useSesion } from '../sesion/contexto'
import { formatearFecha, formatearHoras, plural, useApi } from '../utilidades'

// Ficha completa del empleado: cursos completados, estancias y jornadas y congresos.
export function EmpleadoDetalle() {
  const { id } = useParams()
  const { usuario } = useSesion()
  const navegar = useNavigate()
  const { datos: empleado, error, recargar } = useApi(`/empleados/${id}/`)
  // Ventana abierta: { tipo: 'editar' | 'eliminar' | 'formacion' | 'quitar' | 'estancia' | 'quitarEstancia' | 'asistencia' | 'quitarAsistencia', formacion?, estancia?, asistencia? }
  const [ventana, setVentana] = useState(null)
  const cerrar = () => setVentana(null)
  const guardadoYRecargar = () => {
    cerrar()
    recargar()
  }

  if (error) {
    return (
      <>
        <Volver a="/empleados" texto="Empleados" />
        <Aviso mensajes={error.status === 404 ? 'Este empleado no existe o se ha eliminado.' : error.message} />
      </>
    )
  }
  if (!empleado) return <p className="cargando-pagina">Cargando…</p>

  // Redondeo a 2 decimales: con horas como 1,5 la suma en coma flotante puede dar 0,30000000000000004
  const totalHoras = Math.round(empleado.formaciones.reduce((suma, f) => suma + (f.horas ?? 0), 0) * 100) / 100
  const lado = { id: empleado.id, etiqueta: empleado.nombre_completo }

  return (
    <>
      <Volver a="/empleados" texto="Empleados" />

      <div className="encabezado">
        <div>
          <h1>{empleado.nombre_completo}</h1>
          <p className="encabezado__sub">
            <Situacion activo={empleado.activo} />
            {plural(empleado.formaciones.length, 'curso completado', 'cursos completados')},{' '}
            {plural(totalHoras, 'hora', 'horas')} en total
          </p>
        </div>
        {usuario.puede_editar && (
          <div className="encabezado__acciones">
            <button type="button" className="boton boton--secundario" onClick={() => setVentana({ tipo: 'editar' })}>
              Editar datos
            </button>
            <button type="button" className="boton boton--peligro-suave" onClick={() => setVentana({ tipo: 'eliminar' })}>
              Eliminar
            </button>
          </div>
        )}
      </div>

      <dl className="datos">
        <div><dt>Nº de empleado</dt><dd>{empleado.num_empleado || '—'}</dd></div>
        <div><dt>Grupo profesional</dt><dd>{empleado.grupo_profesional}</dd></div>
        <div><dt>Sede</dt><dd>{empleado.sede_nombre}</dd></div>
        <div><dt>Contrato</dt><dd>{empleado.contrato_nombre ?? '—'}</dd></div>
        <div><dt>Antigüedad</dt><dd>{formatearFecha(empleado.fecha_antiguedad)}</dd></div>
        <div><dt>Baja</dt><dd>{formatearFecha(empleado.fecha_baja)}</dd></div>
      </dl>

      <section className="seccion" aria-labelledby="titulo-cursos">
        <div className="seccion__cabecera">
          <h2 id="titulo-cursos">Cursos completados</h2>
          {usuario.puede_editar && (
            <button type="button" className="boton boton--primario" onClick={() => setVentana({ tipo: 'formacion' })}>
              Registrar curso
            </button>
          )}
        </div>

        {empleado.formaciones.length === 0 ? (
          <p className="vacio">
            Todavía no tiene cursos registrados.
            {usuario.puede_editar && ' Usa «Registrar curso» para añadir el primero.'}
          </p>
        ) : (
          <div className="tabla-contenedor">
            <table className="tabla">
              <thead>
                <tr>
                  <th scope="col">Curso</th>
                  <th scope="col">Nivel</th>
                  <th scope="col" className="num">Horas</th>
                  <th scope="col">Fecha</th>
                  {usuario.puede_editar && <th scope="col"><span className="oculto-visual">Acciones</span></th>}
                </tr>
              </thead>
              <tbody>
                {empleado.formaciones.map((f) => (
                  <tr key={f.id}>
                    <td><Link to={`/cursos/${f.curso}`}>{f.curso_nombre}</Link></td>
                    <td>{f.nivel || '—'}</td>
                    <td className="num">{formatearHoras(f.horas)}</td>
                    <td>{formatearFecha(f.fecha_realizacion)}</td>
                    {usuario.puede_editar && (
                      <td className="acciones">
                        <button
                          type="button"
                          className="boton-enlace"
                          onClick={() => setVentana({ tipo: 'formacion', formacion: f })}
                          aria-label={`Editar ${f.curso_nombre}`}
                        >
                          Editar
                        </button>
                        <button
                          type="button"
                          className="boton-enlace boton-enlace--peligro"
                          onClick={() => setVentana({ tipo: 'quitar', formacion: f })}
                          aria-label={`Quitar ${f.curso_nombre}`}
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
      </section>

      <section className="seccion" aria-labelledby="titulo-estancias">
        <div className="seccion__cabecera">
          <h2 id="titulo-estancias">Estancias</h2>
          {usuario.puede_editar && (
            <button type="button" className="boton boton--primario" onClick={() => setVentana({ tipo: 'estancia' })}>
              Añadir estancia
            </button>
          )}
        </div>

        {empleado.estancias.length === 0 ? (
          <p className="vacio">
            Todavía no tiene estancias registradas.
            {usuario.puede_editar && ' Usa «Añadir estancia» para registrar la primera.'}
          </p>
        ) : (
          <div className="tabla-contenedor">
            <table className="tabla">
              <thead>
                <tr>
                  <th scope="col">Institución</th>
                  <th scope="col">Servicio</th>
                  <th scope="col">Inicio</th>
                  <th scope="col">Fin</th>
                  {usuario.puede_editar && <th scope="col"><span className="oculto-visual">Acciones</span></th>}
                </tr>
              </thead>
              <tbody>
                {empleado.estancias.map((e) => (
                  <tr key={e.id}>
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
                          aria-label={`Editar la estancia en ${e.institucion_nombre}`}
                        >
                          Editar
                        </button>
                        <button
                          type="button"
                          className="boton-enlace boton-enlace--peligro"
                          onClick={() => setVentana({ tipo: 'quitarEstancia', estancia: e })}
                          aria-label={`Quitar la estancia en ${e.institucion_nombre}`}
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
      </section>

      <section className="seccion" aria-labelledby="titulo-asistencias">
        <div className="seccion__cabecera">
          <h2 id="titulo-asistencias">Jornadas y Congresos</h2>
          {usuario.puede_editar && (
            <button type="button" className="boton boton--primario" onClick={() => setVentana({ tipo: 'asistencia' })}>
              Añadir jornada o congreso
            </button>
          )}
        </div>

        {empleado.asistencias.length === 0 ? (
          <p className="vacio">
            Todavía no tiene jornadas ni congresos registrados.
            {usuario.puede_editar && ' Usa «Añadir jornada o congreso» para registrar el primero.'}
          </p>
        ) : (
          <div className="tabla-contenedor">
            <table className="tabla">
              <thead>
                <tr>
                  <th scope="col">Evento</th>
                  <th scope="col">Inicio</th>
                  <th scope="col">Fin</th>
                  {usuario.puede_editar && <th scope="col"><span className="oculto-visual">Acciones</span></th>}
                </tr>
              </thead>
              <tbody>
                {empleado.asistencias.map((a) => (
                  <tr key={a.id}>
                    <td>{a.evento_nombre}</td>
                    <td>{formatearFecha(a.fecha_inicio)}</td>
                    <td>{a.fecha_fin ? formatearFecha(a.fecha_fin) : 'En curso'}</td>
                    {usuario.puede_editar && (
                      <td className="acciones">
                        <button
                          type="button"
                          className="boton-enlace"
                          onClick={() => setVentana({ tipo: 'asistencia', asistencia: a })}
                          aria-label={`Editar la asistencia a ${a.evento_nombre}`}
                        >
                          Editar
                        </button>
                        <button
                          type="button"
                          className="boton-enlace boton-enlace--peligro"
                          onClick={() => setVentana({ tipo: 'quitarAsistencia', asistencia: a })}
                          aria-label={`Quitar la asistencia a ${a.evento_nombre}`}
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
      </section>

      <Modal titulo="Editar datos del empleado" abierto={ventana?.tipo === 'editar'} onCerrar={cerrar} ancho="ancho">
        <EmpleadoForm empleado={empleado} onGuardado={guardadoYRecargar} onCancelar={cerrar} />
      </Modal>

      <Modal titulo="Eliminar empleado" abierto={ventana?.tipo === 'eliminar'} onCerrar={cerrar}>
        <ConfirmarEliminar
          ruta={`/empleados/${empleado.id}/`}
          mensaje={`Se eliminará a ${empleado.nombre_completo}. Si deja la empresa, registra su fecha de baja en lugar de eliminarlo: así se conserva su historial.`}
          onEliminado={() => navegar('/empleados', { replace: true })}
          onCancelar={cerrar}
        />
      </Modal>

      <Modal
        titulo={ventana?.formacion ? 'Editar curso registrado' : 'Registrar curso completado'}
        abierto={ventana?.tipo === 'formacion'}
        onCerrar={cerrar}
      >
        <FormacionForm
          empleado={lado}
          formacion={ventana?.formacion}
          onGuardado={guardadoYRecargar}
          onCancelar={cerrar}
        />
      </Modal>

      <Modal titulo="Quitar curso" abierto={ventana?.tipo === 'quitar'} onCerrar={cerrar}>
        {ventana?.formacion && (
          <ConfirmarEliminar
            ruta={`/formaciones/${ventana.formacion.id}/`}
            mensaje={`Se quitará «${ventana.formacion.curso_nombre}${ventana.formacion.nivel ? ` (nivel ${ventana.formacion.nivel})` : ''}» del historial de ${empleado.nombre_completo}.`}
            textoBoton="Quitar curso"
            onEliminado={guardadoYRecargar}
            onCancelar={cerrar}
          />
        )}
      </Modal>

      <Modal
        titulo={ventana?.estancia ? 'Editar estancia' : 'Añadir estancia'}
        abierto={ventana?.tipo === 'estancia'}
        onCerrar={cerrar}
      >
        <EstanciaForm
          empleado={lado}
          estancia={ventana?.estancia}
          onGuardado={guardadoYRecargar}
          onCancelar={cerrar}
        />
      </Modal>

      <Modal titulo="Quitar estancia" abierto={ventana?.tipo === 'quitarEstancia'} onCerrar={cerrar}>
        {ventana?.estancia && (
          <ConfirmarEliminar
            ruta={`/estancias/${ventana.estancia.id}/`}
            mensaje={`Se quitará la estancia de ${empleado.nombre_completo} en «${ventana.estancia.servicio_nombre}» (${ventana.estancia.institucion_nombre}).`}
            textoBoton="Quitar estancia"
            onEliminado={guardadoYRecargar}
            onCancelar={cerrar}
          />
        )}
      </Modal>

      <Modal
        titulo={ventana?.asistencia ? 'Editar asistencia' : 'Añadir jornada o congreso'}
        abierto={ventana?.tipo === 'asistencia'}
        onCerrar={cerrar}
      >
        <AsistenciaForm
          empleado={lado}
          asistencia={ventana?.asistencia}
          onGuardado={guardadoYRecargar}
          onCancelar={cerrar}
        />
      </Modal>

      <Modal titulo="Quitar asistencia" abierto={ventana?.tipo === 'quitarAsistencia'} onCerrar={cerrar}>
        {ventana?.asistencia && (
          <ConfirmarEliminar
            ruta={`/asistencias/${ventana.asistencia.id}/`}
            mensaje={`Se quitará la asistencia de ${empleado.nombre_completo} a «${ventana.asistencia.evento_nombre}».`}
            textoBoton="Quitar asistencia"
            onEliminado={guardadoYRecargar}
            onCancelar={cerrar}
          />
        )}
      </Modal>
    </>
  )
}