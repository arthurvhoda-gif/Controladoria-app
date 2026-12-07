
BEGIN;

SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

CREATE TABLE public.bi_orcamentos_revisoes_v814 (
    id SERIAL PRIMARY KEY,

    condominio VARCHAR(250) NOT NULL,
    competencia VARCHAR(7) NOT NULL,
    revisao INTEGER NOT NULL,

    valores JSON NOT NULL,
    nomes JSON NOT NULL,

    autor_id INTEGER NOT NULL,
    autor_nome VARCHAR(250) NOT NULL,

    criado_em TIMESTAMP WITH TIME ZONE NOT NULL,

    CONSTRAINT uq_bi_orcamento_revisao_v814
        UNIQUE (condominio, competencia, revisao),

    CONSTRAINT ck_bi_orcamento_revisao_v814
        CHECK (revisao > 0)
);

COMMIT;
