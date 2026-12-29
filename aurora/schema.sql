CREATE TABLE apartamentos (
    numero TEXT PRIMARY KEY
);

CREATE TABLE areas (
    id TEXT PRIMARY KEY,
    nome TEXT NOT NULL,
    taxa REAL NOT NULL CHECK (taxa >= 0)
);

CREATE TABLE reservas (
    codigo TEXT PRIMARY KEY NOT NULL,
    apartamento TEXT NOT NULL REFERENCES apartamentos (numero),
    area TEXT NOT NULL REFERENCES areas (id),
    data TEXT NOT NULL CHECK (data IS date(data)),
    cancelada_em TEXT,
    sessao_id TEXT,
    chamada_id TEXT,
    CHECK ((sessao_id IS NULL) = (chamada_id IS NULL))
);

-- invariant: no máximo uma reserva ativa por área e data (Garantia 5).
CREATE UNIQUE INDEX reservas_ativa_por_area_e_data
    ON reservas (area, data) WHERE cancelada_em IS NULL;

-- invariant: a mesma chamada de tool nunca grava duas vezes.
CREATE UNIQUE INDEX reservas_por_chamada
    ON reservas (sessao_id, chamada_id);

CREATE TABLE visitantes (
    id INTEGER PRIMARY KEY,
    apartamento TEXT NOT NULL REFERENCES apartamentos (numero),
    nome TEXT NOT NULL CHECK (length(trim(nome)) > 0),
    data TEXT NOT NULL CHECK (data IS date(data)),
    sessao_id TEXT,
    chamada_id TEXT,
    CHECK ((sessao_id IS NULL) = (chamada_id IS NULL))
);

CREATE UNIQUE INDEX visitantes_por_chamada
    ON visitantes (sessao_id, chamada_id);

PRAGMA user_version = 1;
