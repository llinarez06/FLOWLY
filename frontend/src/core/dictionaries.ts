/** Diccionarios documentales: listas reutilizables para campos desplegables. */

import type { FieldDefinition, TableColumn } from './taxonomy';

export type DictionaryItem = {
  id: string;
  valor: string;
  orden: number;
  activo: boolean;
};

export type Dictionary = {
  id: string;
  nombre: string;
  descripcion: string | null;
  activo: boolean;
  items: DictionaryItem[];
  created_at: string;
  updated_at: string;
};

type DictionaryField = Pick<FieldDefinition, 'dictionary_id' | 'options'>;
type DictionaryColumn = Pick<TableColumn, 'dictionary_id' | 'options'>;

export function dictionaryOptions(
  field: DictionaryField | DictionaryColumn,
  dictionaries: Dictionary[],
): string[] {
  if (field.dictionary_id) {
    const dictionary = dictionaries.find((item) => item.id === field.dictionary_id);
    return [...(dictionary?.items ?? [])]
      .filter((item) => item.activo)
      .sort((a, b) => a.orden - b.orden || a.valor.localeCompare(b.valor, 'es'))
      .map((item) => item.valor);
  }
  return field.options ?? [];
}

export function activeDictionaries(dictionaries: Dictionary[]): Dictionary[] {
  return dictionaries.filter((dictionary) => dictionary.activo);
}
