import type { IconName } from './Icon';

export type ModuleGuideStep = {
  icon: IconName;
  title: string;
  body: string;
};

export type ModuleGuideRelated = {
  to: string;
  label: string;
};

export type ModuleGuideEntry = {
  id: string;
  title: string;
  icon: IconName;
  summary: string;
  purpose: string;
  steps: ModuleGuideStep[];
  actions: string[];
  tip: string;
  related?: ModuleGuideRelated[];
};

const GUIDES: Record<string, ModuleGuideEntry> = {
  dashboard: {
    id: 'dashboard',
    title: 'Panel de control',
    icon: 'layout-dashboard',
    summary: 'Vista ejecutiva en tiempo real de documentos, validaciones, tareas y vencimientos.',
    purpose:
      'Centraliza el estado operativo de tu organización con cifras reales de la base de datos: documentos cargados, tasa de validación, completitud de expedientes, actividad reciente y vencimientos.',
    steps: [
      {
        icon: 'calendar',
        title: '1. Cambia el período de análisis',
        body: 'Usa los botones 7 d, 30 d o 90 d arriba a la derecha para recalcular tarjetas, tendencias y el gráfico de flujo documental.',
      },
      {
        icon: 'activity',
        title: '2. Explora los gráficos interactivos',
        body: 'Pasa el cursor sobre «Flujo documental» para ver el detalle diario, o activa/oculta las series Cargados y Validados.',
      },
      {
        icon: 'filter',
        title: '3. Filtra vencimientos con un clic',
        body: 'Haz clic en un segmento del gráfico «Estado documental» o en los botones de estado para filtrar la tabla de «Documentos por vencer».',
      },
      {
        icon: 'eye',
        title: '4. Abre y actualiza documentos',
        body: 'Haz clic en cualquier fila de la tabla para previsualizar el documento, ver sus datos o subir una versión renovada.',
      },
    ],
    actions: [
      'Cambiar período (7/30/90 días)',
      'Filtrar por estado documental',
      'Previsualizar documentos por vencer',
      'Ir directo a Nuevo caso o Documentos',
    ],
    tip: 'Cada organización ve únicamente sus propias métricas y su historial. Si acabas de crear una empresa nueva, los indicadores arrancan en cero y se actualizan en cuanto cargues expedientes y documentos.',
    related: [
      { to: '/cases', label: 'Casos y expedientes' },
      { to: '/alerts', label: 'Alertas' },
      { to: '/reports', label: 'Reportes y dashboards' },
    ],
  },

  tasks: {
    id: 'tasks',
    title: 'Tareas y bandeja',
    icon: 'inbox',
    summary: 'Gestiona revisiones, aprobaciones y pendientes asignados a ti o a tu rol.',
    purpose:
      'Reúne todas las tareas pendientes generadas manualmente o por un workflow de aprobación, controlando responsables, prioridades y vencimientos (SLA).',
    steps: [
      {
        icon: 'filter',
        title: '1. Filtra tu bandeja',
        body: 'Alterna entre «Mis tareas», «Sin asignar» o «Todas» y usa el buscador para encontrar pendientes por expediente, documento o estado.',
      },
      {
        icon: 'user-check',
        title: '2. Toma tareas de tu cola',
        body: 'Cuando una tarea llega asignada a tu rol sin responsable fijo, pulsa «Tomar» para asignártela y evitar trabajo duplicado.',
      },
      {
        icon: 'eye',
        title: '3. Revisa el expediente o documento',
        body: 'Abre el vínculo del caso o documento adjunto directamente desde la tarea para validar su información antes de decidir.',
      },
      {
        icon: 'circle-check',
        title: '4. Ejecuta la decisión',
        body: 'Selecciona la acción correspondiente (por ejemplo Aprobar, Rechazar o Pedir corrección), añade un comentario si aplica y completa la tarea.',
      },
    ],
    actions: [
      'Tomar tareas de cola grupal',
      'Aprobar o rechazar revisiones',
      'Controlar vencimientos (SLA)',
      'Consultar historial de tareas cerradas',
    ],
    tip: 'Completar una tarea vinculada a un workflow avanza automáticamente el proceso al siguiente paso configurado y registra la decisión en Auditoría.',
    related: [
      { to: '/workflows', label: 'Workflows' },
      { to: '/cases', label: 'Casos y expedientes' },
    ],
  },

  cases: {
    id: 'cases',
    title: 'Casos y expedientes',
    icon: 'folder',
    summary: 'Crea y administra expedientes de clientes, proveedores, proyectos o cualquier entidad.',
    purpose:
      'Organiza la documentación de tu empresa en expedientes estructurados según las Definiciones de caso configuradas en Taxonomía.',
    steps: [
      {
        icon: 'sliders-horizontal',
        title: '1. Elige el tipo de expediente',
        body: 'Usa el selector de definición (por ejemplo Proveedor, Cliente o Empleado) para filtrar el listado o elegir qué tipo deseas crear.',
      },
      {
        icon: 'plus',
        title: '2. Crea un nuevo expediente',
        body: 'Pulsa «Nuevo caso», completa el código, nombre y los campos dinámicos definidos para ese tipo, y guarda.',
      },
      {
        icon: 'folder',
        title: '3. Abre el expediente',
        body: 'Haz clic sobre cualquier expediente de la lista para entrar a su ficha, subir documentos por categoría, aplicar OCR o editar sus datos.',
      },
      {
        icon: 'search',
        title: '4. Busca y actualiza datos',
        body: 'Usa la barra de búsqueda por código o nombre y el botón «Editar» para mantener al día la información del expediente.',
      },
    ],
    actions: [
      'Crear expedientes por definición',
      'Editar datos y campos dinámicos',
      'Filtrar por tipo o texto',
      'Abrir ficha documental completa',
    ],
    tip: 'Si necesitas un nuevo tipo de expediente (por ejemplo Contratos, Vehículos o Sucursales) o campos adicionales, créalo primero en «Definiciones de caso».',
    related: [
      { to: '/taxonomy', label: 'Definiciones de caso' },
      { to: '/documents', label: 'Documentos' },
    ],
  },

  caseDetail: {
    id: 'caseDetail',
    title: 'Detalle del expediente',
    icon: 'folder',
    summary: 'Sube archivos por categoría, lee cédulas/RIF con OCR, revisa vigencias y lanza workflows.',
    purpose:
      'Es la carpeta digital completa de un expediente: aquí cargas y versionas sus documentos, extraes datos automáticamente con OCR y controlas aprobaciones.',
    steps: [
      {
        icon: 'upload',
        title: '1. Sube documentos en su categoría',
        body: 'Selecciona la categoría documental, pulsa «Subir documento», elige el PDF o imagen, indica la fecha de vencimiento si aplica y guarda.',
      },
      {
        icon: 'sparkles',
        title: '2. Aprovecha la lectura OCR',
        body: 'Al cargar documentos escaneados o imágenes (cédula, RIF, facturas), el sistema extrae texto y fechas sugeridas para agilizar el registro.',
      },
      {
        icon: 'eye',
        title: '3. Previsualiza, edita o versiona',
        body: 'Haz clic en un documento para verlo en ventana emergente sin descargarlo, editar sus metadatos o cargar una nueva versión.',
      },
      {
        icon: 'workflow',
        title: '4. Envía a revisión o inicia un flujo',
        body: 'Desde el expediente o el documento puedes asignar una revisión o iniciar un workflow de aprobación y ver toda la trazabilidad.',
      },
    ],
    actions: [
      'Cargar y versionar archivos',
      'Previsualizar PDF e imágenes',
      'Editar datos del expediente y documentos',
      'Iniciar workflows y ver historial',
    ],
    tip: 'Si una categoría tiene activa la opción «Guardar factura de proveedor», las facturas archivadas allí se vinculan directamente con el expediente del proveedor.',
    related: [
      { to: '/cases', label: 'Volver a expedientes' },
      { to: '/workflows', label: 'Workflows' },
    ],
  },

  hr: {
    id: 'hr',
    title: 'Recursos humanos',
    icon: 'user',
    summary: 'Administra los expedientes laborales de empleados y su documentación vigente.',
    purpose:
      'Acceso directo y enfocado a los expedientes configurados bajo la definición «Empleado»: contratos, cédulas, constancias, reposos y vencimientos laborales.',
    steps: [
      {
        icon: 'plus',
        title: '1. Registra un empleado',
        body: 'Pulsa «Nuevo caso» para crear el expediente del trabajador con sus datos personales y laborales.',
      },
      {
        icon: 'upload',
        title: '2. Carga los documentos laborales',
        body: 'Entra al expediente del empleado y sube cédula, RIF, contrato, certificaciones o exámenes médicos en cada categoría.',
      },
      {
        icon: 'calendar',
        title: '3. Controla fechas de vencimiento',
        body: 'Registra la fecha de vencimiento de documentos temporales (permisos, certificados, contratos) para recibir alertas automáticas.',
      },
      {
        icon: 'search',
        title: '4. Edita o consulta rápidamente',
        body: 'Usa el buscador para localizar cualquier empleado y actualizar sus datos o descargar su documentación.',
      },
    ],
    actions: [
      'Crear y editar fichas de empleados',
      'Archivar documentación laboral',
      'Aplicar OCR a cédula o RIF',
      'Monitorear vencimientos del personal',
    ],
    tip: 'Para personalizar los campos o documentos exigidos a cada empleado, edita la definición «Empleado» en «Definiciones de caso».',
    related: [
      { to: '/taxonomy', label: 'Definiciones de caso' },
      { to: '/alerts', label: 'Alertas' },
    ],
  },

  documents: {
    id: 'documents',
    title: 'Documentos',
    icon: 'file-text',
    summary: 'Explora, busca, previsualiza y revisa todos los documentos de tu organización.',
    purpose:
      'Repositorio centralizado para localizar cualquier archivo cargado en cualquier expediente, filtrar por estado de revisión o categoría y auditar su vigencia.',
    steps: [
      {
        icon: 'search',
        title: '1. Busca y filtra el repositorio',
        body: 'Escribe parte del nombre, archivo o expediente, y combina filtros por estado de revisión (Pendiente, En revisión, Aprobado, Rechazado) o categoría.',
      },
      {
        icon: 'eye',
        title: '2. Previsualiza sin descargar',
        body: 'Haz clic en un documento para abrir el visor emergente, revisar su contenido en pantalla y consultar sus metadatos u OCR.',
      },
      {
        icon: 'clipboard-check',
        title: '3. Aprueba, rechaza o asigna revisión',
        body: 'Desde el visor o las acciones rápidas puedes enviar un documento a revisión, aprobarlo o reemplazarlo con una nueva versión.',
      },
      {
        icon: 'download',
        title: '4. Descarga auditada',
        body: 'Usa el botón de descarga cuando necesites el archivo original; cada descarga queda registrada en Auditoría.',
      },
    ],
    actions: [
      'Búsqueda global de documentos',
      'Visor integrado de PDF e imágenes',
      'Control de versiones y revisión',
      'Descarga segura y auditada',
    ],
    tip: 'Para cargar un documento nuevo siempre se asocia a un expediente y categoría; puedes hacerlo entrando al expediente en «Casos y expedientes».',
    related: [
      { to: '/cases', label: 'Casos y expedientes' },
      { to: '/alerts', label: 'Alertas' },
    ],
  },

  alerts: {
    id: 'alerts',
    title: 'Alertas',
    icon: 'bell',
    summary: 'Monitorea documentos vencidos, próximos a vencer y expedientes con faltantes.',
    purpose:
      'Te avisa a tiempo qué documentos están por caducar o ya vencieron para renovarlos antes de afectar operaciones, contratos o cumplimiento legal.',
    steps: [
      {
        icon: 'calendar',
        title: '1. Ajusta el horizonte de días',
        body: 'Elige la ventana de anticipación (por ejemplo 30, 60 o 90 días) para ver qué documentos requieren renovación pronto.',
      },
      {
        icon: 'filter',
        title: '2. Prioriza por urgencia',
        body: 'Filtra entre documentos Vencidos, Por vencer o Vigentes para atacar primero los casos críticos.',
      },
      {
        icon: 'eye',
        title: '3. Abre y renueva el documento',
        body: 'Haz clic en una alerta para previsualizar el documento actual y subir directamente la versión renovada con su nueva fecha.',
      },
      {
        icon: 'circle-check',
        title: '4. Verifica el cumplimiento',
        body: 'Al actualizar la fecha o cargar la nueva versión, la alerta se recalcula automáticamente en toda la aplicación.',
      },
    ],
    actions: [
      'Filtrar por días de vencimiento',
      'Detectar documentos vencidos',
      'Renovar archivos desde la alerta',
      'Consultar expedientes incompletos',
    ],
    tip: 'Las alertas se alimentan tanto de fechas cargadas manualmente como de las detectadas automáticamente mediante OCR.',
    related: [
      { to: '/documents', label: 'Documentos' },
      { to: '/cases', label: 'Casos y expedientes' },
    ],
  },

  reports: {
    id: 'reports',
    title: 'Reportes y dashboards',
    icon: 'bar-chart-3',
    summary: 'Consulta indicadores estratégicos/operativos y construye reportes exportables a CSV.',
    purpose:
      'Ofrece analítica avanzada de carga documental, cumplimiento de SLA y cuellos de botella, además de un constructor de reportes a medida con exportación a Excel/CSV.',
    steps: [
      {
        icon: 'bar-chart-3',
        title: '1. Revisa el dashboard operativo',
        body: 'Analiza expedientes completos, tasa de aprobación, almacenamiento usado, carga por responsable y procesos en curso.',
      },
      {
        icon: 'table',
        title: '2. Crea un reporte personalizado',
        body: 'En el constructor elige la fuente de datos documental (Expedientes, Documentos, Tareas) o de Pagos y tesorería (Órdenes, Facturas CxP/CxC, Pagos, Inventario, Bancos o Notas de entrega), selecciona columnas y filtros.',
      },
      {
        icon: 'save',
        title: '3. Guarda definiciones reutilizables',
        body: 'Guarda tus reportes frecuentes con nombre propio para volver a ejecutarlos con un clic cuando lo necesites.',
      },
      {
        icon: 'download',
        title: '4. Exporta a CSV, Excel o PDF',
        body: 'Descarga el reporte construido en CSV, libro Excel (.xlsx) o documento PDF listo para compartir.',
      },
    ],
    actions: [
      'Métricas estratégicas y de SLA',
      'Constructor de consultas con filtros',
      'Guardar reportes favoritos',
      'Exportar resultados a CSV',
    ],
    tip: 'Todas las exportaciones quedan registradas en el módulo de Auditoría para garantizar trazabilidad de la información descargada.',
    related: [
      { to: '/', label: 'Panel de control' },
      { to: '/audit', label: 'Auditoría' },
    ],
  },

  audit: {
    id: 'audit',
    title: 'Auditoría',
    icon: 'fingerprint',
    summary: 'Consulta el registro inalterable de cada acción realizada en tu organización.',
    purpose:
      'Mantiene una bitácora protegida con cadena de hashes criptográficos (solo lectura) que registra accesos, cargas, descargas, cambios de rol y movimientos clave.',
    steps: [
      {
        icon: 'filter',
        title: '1. Filtra los eventos',
        body: 'Acota el historial por acción, tipo de entidad (usuario, caso, documento, tesorería) o rango de fechas.',
      },
      {
        icon: 'search',
        title: '2. Inspecciona cada movimiento',
        body: 'Revisa quién ejecutó la acción, la fecha y hora exacta, la descripción y los detalles registrados.',
      },
      {
        icon: 'shield-check',
        title: '3. Verifica la integridad de la cadena',
        body: 'Usa el botón de verificación criptográfica para confirmar que ningún registro ha sido alterado ni eliminado.',
      },
      {
        icon: 'download',
        title: '4. Exporta evidencia de auditoría',
        body: 'Descarga el listado filtrado en formato CSV para revisiones internas o auditorías externas.',
      },
    ],
    actions: [
      'Filtrar por usuario, acción y fecha',
      'Verificar cadena de integridad SHA-256',
      'Consultar trazabilidad de documentos',
      'Exportar bitácora en CSV',
    ],
    tip: 'La base de datos bloquea cualquier modificación o borrado de eventos de auditoría; cada organización solo puede ver su propia bitácora.',
    related: [
      { to: '/users', label: 'Usuarios' },
      { to: '/reports', label: 'Reportes y dashboards' },
    ],
  },

  payments: {
    id: 'payments',
    title: 'Pagos y tesorería',
    icon: 'banknote',
    summary: 'Controla bancos, presupuestos, inventario, facturación fiscal, pagos y contabilidad por empresa.',
    purpose:
      'Módulo financiero integral multiempresa: administra compras a proveedores, ventas con rebaja automática de inventario, facturación fiscal, cuentas bancarias y asientos contables.',
    steps: [
      {
        icon: 'building-2',
        title: '1. Selecciona la empresa activa',
        body: 'Usa el selector superior de empresa para trabajar con los bancos, inventario, facturas y contabilidad independientes de esa compañía.',
      },
      {
        icon: 'arrow-left-right',
        title: '2. Elige el modo y la pestaña',
        body: 'Alterna entre «Modo Compra» (proveedores, órdenes, presupuestos y egresos) y «Modo Venta» (clientes, facturación fiscal, notas de entrega y cobros).',
      },
      {
        icon: 'banknote',
        title: '3. Registra facturas, pagos o movimientos',
        body: 'Emite facturas fiscales, carga pagos afectando el banco y el presupuesto asignado, o registra ingresos y egresos bancarios.',
      },
      {
        icon: 'scale',
        title: '4. Revisa inventario y libro diario',
        body: 'Consulta las existencias actualizadas, el libro diario contable generado automáticamente y ajusta el plan de cuentas o configuración fiscal.',
      },
    ],
    actions: [
      'Cambiar de empresa activa',
      'Modo Compra y Modo Venta',
      'Bancos, presupuestos e inventario',
      'Facturación fiscal, notas de entrega y contabilidad',
    ],
    tip: 'Si necesitas operar otra razón social con bancos, inventario y facturación separados dentro de tu misma organización, regístrala primero en el módulo «Empresas».',
    related: [
      { to: '/companies', label: 'Empresas' },
      { to: '/cases', label: 'Casos y expedientes' },
    ],
  },

  companies: {
    id: 'companies',
    title: 'Empresas',
    icon: 'building-2',
    summary: 'Crea y administra las razones sociales que operan en Pagos y tesorería.',
    purpose:
      'Permite manejar múltiples empresas (razones sociales/RIF) dentro de tu organización, cada una con su propio plan de cuentas, configuración fiscal, bancos, inventario y facturación.',
    steps: [
      {
        icon: 'plus',
        title: '1. Registra una empresa',
        body: 'Pulsa «Nueva empresa» e ingresa razón social, RIF, dirección fiscal, teléfono, correo y moneda principal.',
      },
      {
        icon: 'sparkles',
        title: '2. Inicialización automática',
        body: 'Al crear la empresa, Flowly genera automáticamente su plan de cuentas, mapeo contable, configuración fiscal y cuentas de banco/caja iniciales.',
      },
      {
        icon: 'arrow-up-right',
        title: '3. Abre su tesorería',
        body: 'Pulsa «Abrir tesorería» en cualquier empresa para ir directo a «Pagos y tesorería» filtrado con esa compañía.',
      },
      {
        icon: 'sliders-horizontal',
        title: '4. Edita o desactiva sin perder datos',
        body: 'Actualiza los datos fiscales cuando cambien o desactiva una empresa inoperativa conservando todo su histórico contable.',
      },
    ],
    actions: [
      'Crear múltiples razones sociales',
      'Generar plan de cuentas y config fiscal',
      'Saltar directo a la tesorería de cada empresa',
      'Activar o desactivar sin borrar históricos',
    ],
    tip: '«Empresas» separa razones sociales dentro de tu misma organización. Si eres administrador de plataforma y necesitas crear un cliente externo totalmente aislado, usa «Organizaciones».',
    related: [
      { to: '/payments', label: 'Pagos y tesorería' },
      { to: '/warehouses', label: 'Almacenes' },
    ],
  },

  warehouses: {
    id: 'warehouses',
    title: 'Almacenes',
    icon: 'database',
    summary: 'Registra almacenes y sus ubicaciones por empresa para clasificar todo el inventario.',
    purpose:
      'Permite definir almacenes físicos o lógicos para cada empresa, registrando su ubicación exacta para clasificar y filtrar productos en el inventario de Pagos y tesorería.',
    steps: [
      {
        icon: 'plus',
        title: '1. Crea un almacén por empresa',
        body: 'Pulsa «Nuevo almacén», selecciona la empresa, asigna un código (ej. ALM-01), nombre y su ubicación física.',
      },
      {
        icon: 'database',
        title: '2. Clasifica el inventario',
        body: 'Al crear o editar un producto en «Pagos y tesorería → Inventario», elige el almacén donde se resguarda.',
      },
      {
        icon: 'filter',
        title: '3. Filtra por almacén, producto o categoría',
        body: 'Desde el listado puedes saltar directo al inventario filtrado por ese almacén o combinar filtros en la pestaña Inventario.',
      },
      {
        icon: 'sliders-horizontal',
        title: '4. Actualiza ubicaciones o estado',
        body: 'Edita la ubicación cuando cambie o desactiva almacenes cerrados sin perder el histórico de productos.',
      },
    ],
    actions: [
      'Cargar almacenes por empresa',
      'Registrar ubicación exacta',
      'Clasificar productos por almacén',
      'Filtrar inventario por almacén y categoría',
    ],
    tip: 'Cada empresa solo ve sus propios almacenes al cargar productos en Pagos y tesorería, manteniendo separada la logística de cada compañía.',
    related: [
      { to: '/payments', label: 'Pagos y tesorería' },
      { to: '/companies', label: 'Empresas' },
    ],
  },

  tenants: {
    id: 'tenants',
    title: 'Organizaciones',
    icon: 'building-2',
    summary: 'Crea empresas cliente (tenants) con su propia base de datos aislada y super administrador.',
    purpose:
      'Panel exclusivo del administrador de plataforma para dar de alta organizaciones cliente independientes: cada una tiene sus propios usuarios, expedientes, documentos, tesorería y auditoría.',
    steps: [
      {
        icon: 'plus',
        title: '1. Da de alta una organización',
        body: 'Pulsa «Nueva organización», define su nombre y código Tenant (slug que usarán sus usuarios en la pantalla de inicio de sesión).',
      },
      {
        icon: 'user-check',
        title: '2. Configura su administrador inicial',
        body: 'Ingresa el nombre, correo y contraseña temporal del primer Super Administrador de esa organización.',
      },
      {
        icon: 'lock',
        title: '3. Entrega las credenciales',
        body: 'Copia el código Tenant, correo y clave temporal. En su primer ingreso, el sistema obligará al cliente a definir su propia contraseña segura.',
      },
      {
        icon: 'shield-check',
        title: '4. Controla estado y acceso',
        body: 'Desde el listado puedes activar o suspender una organización cuando lo requieras sin afectar a las demás.',
      },
    ],
    actions: [
      'Crear organizaciones cliente aisladas',
      'Generar Super Administrador inicial',
      'Activar o suspender acceso por cliente',
      'Aislamiento estricto por tenant_id y RLS',
    ],
    tip: 'Cada organización tiene aislamiento total: los usuarios de una empresa nunca pueden ver expedientes, documentos ni reportes de otra.',
    related: [{ to: '/users', label: 'Usuarios' }],
  },

  users: {
    id: 'users',
    title: 'Usuarios',
    icon: 'users',
    summary: 'Crea cuentas de tu equipo, asigna roles, desbloquea accesos y restablece contraseñas.',
    purpose:
      'Administra quién puede acceder a tu organización en Flowly y qué rol (permisos por módulo) tiene cada persona.',
    steps: [
      {
        icon: 'plus',
        title: '1. Crea un usuario nuevo',
        body: 'Pulsa «Nuevo usuario», ingresa nombre completo, correo, contraseña temporal segura y marca uno o más roles.',
      },
      {
        icon: 'shield-check',
        title: '2. Revisa la vista previa de permisos',
        body: 'Al seleccionar roles verás de inmediato qué módulos y acciones podrá usar esa persona antes de guardar.',
      },
      {
        icon: 'lock',
        title: '3. Desbloquea o restablece claves',
        body: 'Si alguien bloquea su cuenta por intentos fallidos, usa «Desbloquear». También puedes asignar una clave temporal que deberá cambiar al entrar.',
      },
      {
        icon: 'user',
        title: '4. Edita roles o desactiva cuentas',
        body: 'Actualiza los roles asignados o desactiva un usuario que ya no pertenece a la empresa; sus sesiones activas se cerrarán de inmediato.',
      },
    ],
    actions: [
      'Crear y editar usuarios del equipo',
      'Asignar uno o varios roles',
      'Desbloquear cuentas y rotar contraseñas',
      'Desactivar usuarios revocando sesiones',
    ],
    tip: 'Si necesitas un perfil de permisos específico (por ejemplo «Solo consulta», «Analista RRHH» o «Tesorería»), créalo primero en «Roles y permisos».',
    related: [
      { to: '/rbac/roles', label: 'Roles y permisos' },
      { to: '/audit', label: 'Auditoría' },
    ],
  },

  roles: {
    id: 'roles',
    title: 'Roles y permisos',
    icon: 'shield-check',
    summary: 'Define perfiles de acceso marcando exactamente qué módulos y acciones puede usar cada rol.',
    purpose:
      'Control de acceso basado en roles (RBAC) granular: controla por módulo quién puede leer, crear, editar, eliminar, aprobar o exportar información.',
    steps: [
      {
        icon: 'plus',
        title: '1. Crea o selecciona un rol',
        body: 'Elige un rol existente en la lista izquierda o pulsa «Nuevo rol» para definir un perfil desde cero (por ejemplo Analista, Auditor o Tesorero).',
      },
      {
        icon: 'list-checks',
        title: '2. Marca los permisos por módulo',
        body: 'Activa las casillas exactas de cada sección (Operación, Análisis y Configuración) o marca todos los permisos de un módulo de una vez.',
      },
      {
        icon: 'save',
        title: '3. Guarda los cambios',
        body: 'Pulsa «Guardar cambios». Los nuevos permisos se aplican automáticamente a los usuarios que tengan asignado ese rol.',
      },
      {
        icon: 'users',
        title: '4. Asígnalo a tus usuarios',
        body: 'Ve al módulo «Usuarios» y vincula el rol a las personas que deban operar con ese nivel de acceso.',
      },
    ],
    actions: [
      'Crear roles personalizados por área',
      'Activar permisos granulares por acción',
      'Proteger módulos sensibles (Auditoría, Pagos)',
      'Aplicar cambios sin reiniciar sesiones',
    ],
    tip: 'Por seguridad, sigue el principio de menor privilegio: otorga a cada rol solo los módulos y acciones que realmente necesita para su trabajo diario.',
    related: [
      { to: '/users', label: 'Usuarios' },
      { to: '/audit', label: 'Auditoría' },
    ],
  },

  workflows: {
    id: 'workflows',
    title: 'Workflows',
    icon: 'workflow',
    summary: 'Diseña, conecta y activa flujos de aprobación paso a paso sin pasos sueltos.',
    purpose:
      'Automatiza revisiones y aprobaciones encadenando pasos con responsables, plazos (SLA) y decisiones (Aprobar, Rechazar, Devolver) que generan tareas automáticamente.',
    steps: [
      {
        icon: 'file-text',
        title: '1. Define el flujo y el inicio',
        body: 'Asigna nombre, descripción y marca «Activo» cuando el proceso esté listo para ejecutarse desde casos o documentos.',
      },
      {
        icon: 'plus',
        title: '2. Agrega y conecta los pasos',
        body: 'Pulsa «+ Agregar paso» para cada etapa. Define tipo (revisión, aprobación o carga), responsable, plazo en horas y las decisiones posibles.',
      },
      {
        icon: 'workflow',
        title: '3. Revisa la vista del proceso',
        body: 'Comprueba en «Vista del proceso» que todos los pasos estén conectados desde el inicio y lleguen correctamente a «Fin del proceso».',
      },
      {
        icon: 'play',
        title: '4. Configura correos automáticos de Pagos y tesorería',
        body: 'En la pestaña «Correo automático» configura tu servidor SMTP y activa plantillas automáticas para notificar a proveedores y clientes al emitir órdenes, facturación fiscal, notas de entrega o pagos.',
      },
    ],
    actions: [
      'Diseñar flujos multi-paso con SLA',
      'Asignar pasos por rol o usuario',
      'Configurar envío SMTP y plantillas de correo',
      'Notificar órdenes, facturas y notas de entrega automáticamente',
    ],
    tip: 'Al pulsar «+ Agregar paso», la acción principal del paso anterior se enlaza automáticamente con el nuevo paso para evitar rutas desconectadas.',
    related: [
      { to: '/tasks', label: 'Tareas y bandeja' },
      { to: '/cases', label: 'Casos y expedientes' },
    ],
  },

  taxonomy: {
    id: 'taxonomy',
    title: 'Definiciones de caso',
    icon: 'sliders-horizontal',
    summary: 'Configura los tipos de expediente, sus campos dinámicos y las categorías de documentos.',
    purpose:
      'Es la estructura adaptable de Flowly: aquí diseñas sin programar qué tipos de expedientes usa tu empresa (Proveedores, Clientes, Empleados, Contratos) y qué datos y documentos exige cada uno.',
    steps: [
      {
        icon: 'plus',
        title: '1. Crea una definición de caso',
        body: 'Pulsa «Nueva definición», escribe el nombre (por ejemplo Proveedor o Cliente) y una breve descripción.',
      },
      {
        icon: 'sliders-horizontal',
        title: '2. Agrega campos dinámicos',
        body: 'Define los datos propios del expediente (RIF, fecha de ingreso, país, teléfono, listas desplegables) usando el constructor de campos.',
      },
      {
        icon: 'folder',
        title: '3. Configura categorías documentales',
        body: 'Añade las carpetas o tipos de documento que llevará cada expediente (RIF, Acta constitutiva, Contrato, Facturas) y sus campos opcionales.',
      },
      {
        icon: 'save',
        title: '4. Guarda y usa en Expedientes',
        body: 'Guarda los cambios; de inmediato aparecerá la nueva definición disponible al crear expedientes en «Casos y expedientes».',
      },
    ],
    actions: [
      'Crear tipos de expediente a medida',
      'Construir formularios dinámicos',
      'Definir categorías documentales obligatorias',
      'Vincular diccionarios y facturas de proveedor',
    ],
    tip: 'En una categoría documental puedes activar «Guardar factura de proveedor» para que las facturas cargadas queden vinculadas con Tesorería y el expediente del proveedor.',
    related: [
      { to: '/dictionaries', label: 'Diccionarios documentales' },
      { to: '/cases', label: 'Casos y expedientes' },
    ],
  },

  branches: {
    id: 'branches',
    title: 'Sucursales y tiendas',
    icon: 'building-2',
    summary:
      'Registra las sucursales, tiendas y puntos de venta de cada empresa y asígnalas al perfil de los usuarios.',
    purpose:
      'Permite estructurar las sedes físicas o comerciales de cada empresa de tu organización, vincular usuarios con perfil de Sucursal/Tienda y controlar sus permisos desde Roles y permisos.',
    steps: [
      {
        icon: 'plus',
        title: '1. Crea una sucursal o tienda',
        body: 'Pulsa «Nueva sucursal / tienda», selecciona la empresa, indica el código, tipo (Sucursal, Tienda o Punto de venta), ubicación, responsable y teléfono.',
      },
      {
        icon: 'shield-check',
        title: '2. Define permisos en Roles y permisos',
        body: 'En Roles y permisos puedes usar la plantilla «Perfil Sucursal / Tienda» o personalizar exactamente qué módulos y acciones tendrá el usuario.',
      },
      {
        icon: 'users',
        title: '3. Asigna la sucursal al usuario',
        body: 'Desde Usuarios, al crear o editar una cuenta selecciona su Perfil de Sucursal / Tienda junto con su rol.',
      },
      {
        icon: 'filter',
        title: '4. Administra por empresa y estado',
        body: 'Filtra el directorio por empresa, tipo o búsqueda, y activa o desactiva sedes sin perder el historial.',
      },
    ],
    actions: [
      'Registrar sucursales, tiendas y puntos de venta por empresa',
      'Asignar perfil de sucursal/tienda al crear usuarios',
      'Controlar permisos por módulo desde Roles y permisos',
      'Filtrar por empresa, tipo o ubicación',
    ],
    tip: 'Cada empresa de tu organización mantiene sus propias sucursales y tiendas separadas. Un usuario sin sucursal fija mantiene acceso general según su rol.',
    related: [
      { to: '/users', label: 'Usuarios' },
      { to: '/rbac/roles', label: 'Roles y permisos' },
      { to: '/companies', label: 'Empresas' },
    ],
  },

  dictionaries: {
    id: 'dictionaries',
    title: 'Diccionarios documentales',
    icon: 'database',
    summary: 'Crea listas desplegables reutilizables para estandarizar datos en tus formularios.',
    purpose:
      'Centraliza catálogos de opciones (por ejemplo Tipo de documento, Bancos, Países, Departamentos o Estados) para reutilizarlos en los campos dinámicos de Taxonomía.',
    steps: [
      {
        icon: 'plus',
        title: '1. Crea un diccionario',
        body: 'Pulsa «Nuevo diccionario», dale un nombre claro (por ejemplo «Departamentos») y una descripción opcional.',
      },
      {
        icon: 'list-checks',
        title: '2. Agrega sus valores',
        body: 'Añade cada opción del catálogo con su etiqueta y orden. Puedes activar, desactivar o editar valores cuando lo necesites.',
      },
      {
        icon: 'sliders-horizontal',
        title: '3. Conéctalo en Taxonomía',
        body: 'Ve a «Definiciones de caso», crea un campo de tipo selección y elige este diccionario como fuente de opciones.',
      },
      {
        icon: 'circle-check',
        title: '4. Mantén datos uniformes',
        body: 'Todos los expedientes y reportes usarán exactamente las mismas opciones, evitando errores de escritura y facilitando los filtros.',
      },
    ],
    actions: [
      'Crear catálogos de opciones',
      'Agregar, ordenar o desactivar ítems',
      'Reutilizar listas en múltiples formularios',
      'Estandarizar reportes y búsquedas',
    ],
    tip: 'Desactivar un valor del diccionario evita que se elija en nuevos expedientes sin borrar el dato en los registros históricos que ya lo usaban.',
    related: [{ to: '/taxonomy', label: 'Definiciones de caso' }],
  },

  pos: {
    id: 'pos',
    title: 'POS / Caja',
    icon: 'shopping-cart',
    summary:
      'Punto de venta de sucursal o tienda: arma el carrito con stock del almacén asignado, cobra al contado, por Cashea o a crédito y rebaja inventario al instante.',
    purpose:
      'Permite al personal de caja de cada sucursal o tienda vender productos del inventario de su almacén, emitir factura fiscal y enviar saldos financiados a CxC y Cobros.',
    steps: [
      {
        icon: 'building-2',
        title: '1. Verifica tu sucursal y almacén',
        body: 'Si tu usuario tiene una sucursal/tienda asignada, el catálogo muestra automáticamente los productos disponibles en su almacén.',
      },
      {
        icon: 'shopping-cart',
        title: '2. Arma el carrito y asocia el cliente',
        body: 'Agrega productos con stock disponible y selecciona al cliente registrado en el sistema para vincular y archivar la factura.',
      },
      {
        icon: 'banknote',
        title: '3. Elige Contado, Cashea o Crédito',
        body: 'En Contado se cobra el total en caja. En Cashea o Crédito defines el porcentaje de inicial y las cuotas; el saldo pendiente entra directo a CxC y Cobros.',
      },
      {
        icon: 'file-text',
        title: '4. Emite y entrega el comprobante',
        body: 'Al confirmar se rebaja el inventario automáticamente, se genera la factura fiscal imprimible y queda trazado en tesorería.',
      },
    ],
    actions: [
      'Vender productos filtrados por sucursal y almacén',
      'Gestionar carrito con control de stock en tiempo real',
      'Cobrar al contado, con Cashea o a crédito (inicial + cuotas)',
      'Enviar saldo financiado automáticamente a CxC y Cobros',
    ],
    tip: 'Asigna el almacén de cada tienda en Configuración → Sucursales / Tiendas y otorga el permiso POS / Caja en Roles y permisos.',
    related: [
      { to: '/payments?tab=cuentas', label: 'CxC y Cobros' },
      { to: '/branches', label: 'Sucursales / Tiendas' },
    ],
  },
};

export function getModuleGuide(pathname: string): ModuleGuideEntry {
  if (pathname === '/' || pathname === '') return GUIDES.dashboard;
  if (pathname.startsWith('/cases/')) return GUIDES.caseDetail;
  if (pathname === '/cases') return GUIDES.cases;
  if (pathname.startsWith('/hr')) return GUIDES.hr;
  if (pathname.startsWith('/documents')) return GUIDES.documents;
  if (pathname.startsWith('/tasks')) return GUIDES.tasks;
  if (pathname.startsWith('/alerts')) return GUIDES.alerts;
  if (pathname.startsWith('/reports')) return GUIDES.reports;
  if (pathname.startsWith('/audit')) return GUIDES.audit;
  if (pathname.startsWith('/pos')) return GUIDES.pos;
  if (pathname.startsWith('/payments')) return GUIDES.payments;
  if (pathname.startsWith('/companies')) return GUIDES.companies;
  if (pathname.startsWith('/branches')) return GUIDES.branches;
  if (pathname.startsWith('/warehouses')) return GUIDES.warehouses;
  if (pathname.startsWith('/tenants')) return GUIDES.tenants;
  if (pathname.startsWith('/users')) return GUIDES.users;
  if (pathname.startsWith('/rbac')) return GUIDES.roles;
  if (pathname.startsWith('/workflows')) return GUIDES.workflows;
  if (pathname.startsWith('/taxonomy')) return GUIDES.taxonomy;
  if (pathname.startsWith('/dictionaries')) return GUIDES.dictionaries;
  return GUIDES.dashboard;
}

export const ALL_MODULE_GUIDES = GUIDES;
