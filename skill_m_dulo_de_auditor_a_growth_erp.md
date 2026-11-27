# Skill: Construcción de Vista Principal — Módulo de Auditoría (GROWTH ERP)

## 1. Descripción General
Esta *skill* define la arquitectura, el sistema de diseño y la estructura de componentes necesaria para construir la vista principal (`landing` o *hub* de accesos rápidos) del **Módulo de Auditoría** dentro del ecosistema **GROWTH - ERP** (Angular).

---

## 2. Contexto Técnico
- **Framework:** Angular (Standalone Components / Angular Material o Tailwind CSS).
- **Ruta base:** `/growth-manager/auditoria`
- **Layout:** Dashboard administrativo con Sidebar fijo a la izquierda, Topbar superior, Área de contenido principal con fondo suavizado y Footer institucional.

---

## 3. Sistema de Diseño (Design Tokens)

### Paleta de Colores
- **Fondo Principal (Canvas):** `#F2F7F6` / `#EDF4F3` (Gris verdoso muy claro).
- **Superficie de Tarjetas:** `#FFFFFF` (Blanco puro) con sombras suaves (`0 4px 20px rgba(0, 0, 0, 0.03)`).
- **Color Primario (Brand Teal):** `#0D9488` / `#149B8E` (Verde azulado corporativo).
- **Color Primario Hover:** `#0F766E`.
- **Acento Suave (Icon Badges & Active States):** `#E6F4F1` (Fondo verde menta pálido).
- **Texto Principal:** `#1E293B` (Slate oscuro).
- **Texto Secundario / Descripciones:** `#64748B` (Slate medio).
- **Bordes y Divisores:** `#E2E8F0`.

### Tipografía
- **Familia:** `Inter`, `Plus Jakarta Sans` o `Roboto`.
- **Títulos de Página (H1):** `24px` - `28px`, Bold (`700`), color `#1E293B`.
- **Subtítulos de Sección (H2):** `16px` - `18px`, SemiBold (`600`), color `#1E293B`.
- **Títulos de Tarjeta (H3):** `15px` - `16px`, SemiBold (`600`), color `#1E293B`.
- **Cuerpo / Descripción:** `13px` - `14px`, Regular (`400`), color `#64748B`.
- **Badges / Eyebrows:** `11px`, Bold (`700`), Uppercase, Tracking `0.05em`.

---

## 4. Estructura de la Interfaz (Layout)

### A. Sidebar Izquierdo (Navegación Global)
- **Header:** Logo **GROWTH** + Selector de contexto (`Menú principal` / `GROWTH - ERP`) con botón colapsable (`<`).
- **Sección OPERACIÓN:**
  - Configuración
  - Carga Masiva
  - Compras
  - Inventario
  - Producción
  - Ventas
- **Sección CONTROL:**
  - Administración
  - Reportes
  - **Auditoría** *(Estado Activo: fondo `#E6F4F1`, texto e icono en `#0D9488`, borde izquierdo indicador o pill redondeada con flecha `>`)*.
- **Footer del Sidebar:** Badge con logo, texto `GROWTH` y subtítulo `Versión 0.7.0`.

### B. Topbar Superior
- **Izquierda:**
  - Breadcrumb: `GROWTH / AUDITORÍA` (en mayúsculas pequeñas).
  - Título actual: `Auditoría`.
- **Derecha:**
  - Botón toggle de tema (Icono de luna / modo oscuro).
  - Perfil de usuario: Avatar circular verde con inicial (`F`) + nombre (`fdavila`) + dropdown.

### C. Hero Banner del Módulo
Tarjeta horizontal con esquinas redondeadas (`16px`), fondo blanco con un ligero degradado sutil hacia el verde menta en el extremo izquierdo/derecho:
- **Columna Izquierda:**
  - *Eyebrow:* Icono de escudo + texto `MÓDULO DE AUDITORÍA` en color `#0D9488`.
  - *Título:* `Auditoría` (`28px`, Bold).
  - *Descripción:* `"Revisa la trazabilidad de operaciones, estados, costos y tasas de cambio del sistema."`
- **Columna Derecha (Acciones Rápidas de Cabecera):**
  - Botón secundario (Outline/Ghost): `[Icono Reloj] Históricos`
  - Botón secundario (Outline/Ghost): `[Icono Pulso/Actividad] Operaciones`
  - Botón primario (Solid Teal `#0D9488`): `[Icono Ojo] Ver auditoría`

### D. Sección "Accesos rápidos" (Grid de Tarjetas)
- **Cabecera de Sección:**
  - Título: `Accesos rápidos`
  - Subtítulo: `Selecciona el histórico o la vista de auditoría que necesitas consultar.`
- **Grid Responsivo:** 5 columnas en pantallas grandes (`grid-template-columns: repeat(5, 1fr)`), adaptándose a 3 o 2 en pantallas medianas. Gap de `16px` - `20px`.
- **Estructura de cada Tarjeta (`AuditQuickAccessCard`):**
  - Padding: `24px`, `border-radius: 16px`, fondo blanco, borde sutil `#E2E8F0`.
  - **Icono superior:** Contenedor cuadrado con bordes redondeados (`40px x 40px`, `border-radius: 10px`), fondo `#E6F4F1`, icono en `#0D9488`.
  - **Título:** Texto en negrita (`15px`).
  - **Descripción:** Texto explicativo de 3 líneas máximo (`13px`, color `#64748B`).
  - **Footer de tarjeta (Action Link):** Alineado a la derecha, texto en `#0D9488` (`13px`, SemiBold) acompañado de una flecha `→`.

#### Contenido de las 5 Tarjetas:
1. **Auditoría del sistema**
   - *Icono:* Ojo (`visibility`).
   - *Descripción:* "Consulta accesos, modificaciones, eliminaciones y eventos clave realizados por los usuarios."
   - *Acción:* `Ver registros →`
2. **Histórico de tasa de cambio**
   - *Icono:* Sincronización / Recarga (`sync` / `refresh`).
   - *Descripción:* "Revisa los cambios diarios de tasa, tanto automáticos como manuales."
   - *Acción:* `Ver histórico →`
3. **Histórico de costos y precios**
   - *Icono:* Etiqueta de precio (`sell` / `local_offer`).
   - *Descripción:* "Consulta cuándo y quién actualizó costos, precios, listas y ajustes comerciales."
   - *Acción:* `Ver cambios →`
4. **Histórico de operaciones**
   - *Icono:* Balanza / Flujo (`balance` / `account_tree`).
   - *Descripción:* "Revisa anulaciones, aprobaciones, movimientos sensibles y acciones que afectan procesos clave."
   - *Acción:* `Ver operaciones →`
5. **Reversos y estados**
   - *Icono:* Historial / Reverso (`history` / `replay`).
   - *Descripción:* "Consulta devoluciones, reversos y transiciones de estado que modifican el flujo normal."
   - *Acción:* `Ver estados →`

### E. Footer Institucional
- Contenedor blanco redondeado en la parte inferior del área de trabajo:
  - **Izquierda:** Logo `GROWTH` + `"Gestión integral de tu operación"`.
  - **Centro:** `"Realizado por el equipo de TEAM GROWTH · © 2026 Todos los derechos reservados"`.
  - **Derecha:** Dos *badges* tipo píldora: `[Escudo] Entorno seguro` y `[Engranaje/Tag] Versión 0.7.0`.

---

## 5. Modelo de Datos Sugerido (TypeScript / Angular)

```typescript
export interface AuditAccessCard {
  id: string;
  title: string;
  description: string;
  icon: string;
  actionLabel: string;
  route: string;
}

export const AUDIT_QUICK_ACCESS: AuditAccessCard[] = [
  {
    id: 'system-audit',
    title: 'Auditoría del sistema',
    description: 'Consulta accesos, modificaciones, eliminaciones y eventos clave realizados por los usuarios.',
    icon: 'visibility',
    actionLabel: 'Ver registros',
    route: '/growth-manager/auditoria/sistema'
  },
  {
    id: 'exchange-rate-history',
    title: 'Histórico de tasa de cambio',
    description: 'Revisa los cambios diarios de tasa, tanto automáticos como manuales.',
    icon: 'refresh',
    actionLabel: 'Ver histórico',
    route: '/growth-manager/auditoria/tasas-cambio'
  },
  {
    id: 'costs-prices-history',
    title: 'Histórico de costos y precios',
    description: 'Consulta cuándo y quién actualizó costos, precios, listas y ajustes comerciales.',
    icon: 'sell',
    actionLabel: 'Ver cambios',
    route: '/growth-manager/auditoria/costos-precios'
  },
  {
    id: 'operations-history',
    title: 'Histórico de operaciones',
    description: 'Revisa anulaciones, aprobaciones, movimientos sensibles y acciones que afectan procesos clave.',
    icon: 'balance',
    actionLabel: 'Ver operaciones',
    route: '/growth-manager/auditoria/operaciones'
  },
  {
    id: 'reversals-states',
    title: 'Reversos y estados',
    description: 'Consulta devoluciones, reversos y transiciones de estado que modifican el flujo normal.',
    icon: 'history',
    actionLabel: 'Ver estados',
    route: '/growth-manager/auditoria/reversos-estados'
  }
];
```

---

## 6. Criterios de Aceptación (Checklist de Implementación)
- [ ] Las 5 tarjetas mantienen la misma altura (`height: 100%`) mediante Flexbox/Grid, manteniendo el enlace de acción alineado al fondo (`mt-auto`).
- [ ] Al hacer *hover* sobre las tarjetas de acceso rápido, se aplica una transición suave (`translateY(-2px)`) y un ligero incremento en la sombra o color del borde (`#0D9488`).
- [ ] El menú lateral resalta correctamente la ruta activa `/growth-manager/auditoria`.
- [ ] Diseño totalmente responsivo para resoluciones de escritorio (`1920px`, `1366px`) y tablets.