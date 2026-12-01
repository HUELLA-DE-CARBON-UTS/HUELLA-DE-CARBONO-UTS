from sqlalchemy.orm import Session

from app.domain.entities.usuario import Usuario
from app.repositories.adapters.usuario_repositorio_sqlalchemy import UsuarioRepositorioSQLAlchemy


def consultar_usuarios_por_sede(db: Session, id_sede: str) -> list[Usuario]:
    return UsuarioRepositorioSQLAlchemy(db).buscar(id_sedes=[id_sede])
