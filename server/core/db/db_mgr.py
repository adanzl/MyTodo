import json
import re
import traceback
from datetime import datetime
from typing import Any, Dict, List, Optional, Union, cast

from flask import Flask
from sqlalchemy import Date, DateTime, MetaData, Table, func, inspect, select, text, update
from sqlalchemy.engine import Connection

from core.config import app_logger, config
from core.config.const import (DB_CODE_ERROR, DB_CODE_ERROR_RUNTIME, DB_CODE_SUCCESS)
from core.db import db_obj
from core.models.coin_history import CoinHistory
from core.models.score_history import ScoreHistory
from core.models.user import User
from core.utils import fmt_ts

log = app_logger

DB_NAME = "data.db"
TABLE_SAVE = "t_user_save"
SCORE_HISTORY_TABLE = "t_score_history"
COIN_HISTORY_TABLE = "t_coin_history"
SCHEDULE_CONTENT_VERSION_DDL = """
CREATE TABLE IF NOT EXISTS t_schedule_content_version (
    schedule_id INTEGER NOT NULL REFERENCES t_schedule(id) ON DELETE CASCADE,
    effective_date TEXT NOT NULL,
    content TEXT NOT NULL,
    PRIMARY KEY (schedule_id, effective_date)
)
"""


def ensure_schedule_schema(connection: Connection) -> None:
    connection.execute(text(SCHEDULE_CONTENT_VERSION_DDL))
    inspector = inspect(connection)
    for table in ('t_schedule', 't_schedule_save'):
        if inspector.has_table(table) and 'coin' not in {column['name'] for column in inspector.get_columns(table)}:
            connection.execute(text(f'ALTER TABLE {table} ADD COLUMN coin INTEGER NOT NULL DEFAULT 0'))


def _clone_sqlite_ddl(sql: str, source_table: str, target_table: str) -> str:
    """把 sqlite_master 里的 DDL 从 source 表名克隆到 target（含常见索引名）。"""
    out = re.sub(rf"\b{re.escape(source_table)}\b", target_table, sql)
    out = out.replace("idx_score", "idx_coin")
    out = out.replace("sqlite_autoindex_t_score", "sqlite_autoindex_t_coin")
    return out


def _parse_datetime_string(value: str) -> datetime:
    """把 ISO/常见时间字符串解析为 naive datetime（本地时区）。"""
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        parsed = datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S")
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def _coerce_sql_value(col: Any, value: Any) -> Any:
    """按列类型转换写入值；DateTime/Date 列不接受原始字符串。"""
    if value is None or not isinstance(value, str):
        return value
    col_type = getattr(col, "type", None)
    if isinstance(col_type, DateTime):
        try:
            return _parse_datetime_string(value)
        except ValueError:
            return value
    if isinstance(col_type, Date):
        try:
            return _parse_datetime_string(value).date()
        except ValueError:
            try:
                return datetime.strptime(value[:10], "%Y-%m-%d").date()
            except ValueError:
                return value
    return value


class DbMgr:
    """数据库管理类，封装通用 CRUD 操作"""

    def __init__(self):
        self._initialized = False

    def init(self, app: Flask) -> None:
        """初始化数据库连接"""
        # 防止重复初始化
        if self._initialized:
            return

        app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False  # 关闭修改跟踪（减少内存消耗）

        db_uri = 'sqlite:///./' + DB_NAME
        app.config['SQLALCHEMY_DATABASE_URI'] = db_uri

        # 针对 SQLite，SQLAlchemy 默认使用 NullPool，它会忽略 pool_size 等参数。
        # 为清晰起见，我们只设置必要的参数，并明确告知 gevent/多线程环境需要关闭线程检查。
        if 'sqlite' in db_uri:
            app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {'connect_args': {'check_same_thread': False}}
            log.info("DbMgr init with SQLite, using default NullPool and connect_args={'check_same_thread': False}")
        else:
            # 为其他数据库（如 PostgreSQL/MySQL）保留连接池配置
            app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
                'pool_size': config.DB_POOL_SIZE,
                'max_overflow': config.DB_MAX_OVERFLOW,
                'pool_recycle': config.DB_POOL_RECYCLE,
                'pool_pre_ping': config.DB_POOL_PRE_PING,
            }
            log.info(f"DbMgr init with pool_size={config.DB_POOL_SIZE}, max_overflow={config.DB_MAX_OVERFLOW}, "
                     f"pool_recycle={config.DB_POOL_RECYCLE}, pool_pre_ping={config.DB_POOL_PRE_PING}")

        self._app = app
        db_obj.init_app(app)
        self._initialized = True
        with app.app_context():
            self.ensure_t_coin_history_table()
            with db_obj.engine.begin() as connection:
                connection.execute(text('BEGIN IMMEDIATE'))
                ensure_schedule_schema(connection)

    def playlist_operation(self, operation, *args, **kwargs):
        from core.db import playlist_store
        if not self._initialized:
            raise RuntimeError('数据库尚未初始化')
        with self._app.app_context():
            playlist_store.ensure(db_obj.engine)
            return getattr(playlist_store, operation)(db_obj.engine, *args, **kwargs)

    def ensure_t_coin_history_table(self) -> None:
        """若缺少 t_coin_history，则按 t_score_history 的 SQLite 结构克隆（含索引）。"""
        inspector = inspect(db_obj.engine)
        if inspector.has_table(COIN_HISTORY_TABLE):
            return

        if "sqlite" not in str(db_obj.engine.url):
            db_obj.create_all()
            log.info("created %s via create_all (non-sqlite)", COIN_HISTORY_TABLE)
            return

        if not inspector.has_table(SCORE_HISTORY_TABLE):
            db_obj.create_all()
            log.info("created %s via create_all (no %s)", COIN_HISTORY_TABLE, SCORE_HISTORY_TABLE)
            return

        source = SCORE_HISTORY_TABLE
        target = COIN_HISTORY_TABLE
        try:
            row = db_obj.session.execute(
                text("SELECT sql FROM sqlite_master WHERE type='table' AND name=:name"),
                {"name": source},
            ).fetchone()
            if not row or not row[0]:
                db_obj.create_all()
                return

            create_sql = _clone_sqlite_ddl(row[0], source, target)
            db_obj.session.execute(text(create_sql))

            idx_rows = db_obj.session.execute(
                text(
                    "SELECT sql FROM sqlite_master WHERE type='index' "
                    "AND tbl_name=:tbl AND sql IS NOT NULL"
                ),
                {"tbl": source},
            ).fetchall()
            for (idx_sql,) in idx_rows:
                new_sql = _clone_sqlite_ddl(idx_sql, source, target)
                try:
                    db_obj.session.execute(text(new_sql))
                except Exception as idx_err:
                    log.warning("skip index while creating %s: %s", target, idx_err)

            db_obj.session.commit()
            log.info("created %s cloned from %s", target, source)
        except Exception as e:
            db_obj.session.rollback()
            log.error("ensure %s failed: %s", target, e)
            traceback.print_exc()

    def set_save(self, id: Optional[int], user_name: Optional[str], data: str) -> Dict[str, Any]:
        """
        保存或更新用户数据到 t_user_save 表。
        如果 id 存在，则更新；否则插入新记录。
        """
        try:
            metadata = MetaData()
            table_obj = Table(TABLE_SAVE, metadata, autoload_with=db_obj.engine)
            if id:
                # 查找是否存在
                stmt_sel = select(table_obj).where(table_obj.c.id == id)
                result = db_obj.session.execute(stmt_sel).fetchone()
                if result:
                    # 存在则更新
                    stmt_upd = table_obj.update().where(table_obj.c.id == id).values(user_name=user_name, data=data)
                    db_obj.session.execute(stmt_upd)
                else:
                    # 不存在则插入
                    stmt_ins = table_obj.insert().values(id=id, user_name=user_name, data=data)
                    res = db_obj.session.execute(stmt_ins)
                    id = res.inserted_primary_key[0] if res.inserted_primary_key else id  # type: ignore[attr-defined]
            else:
                # 没有 id 直接插入
                stmt_ins = table_obj.insert().values(user_name=user_name, data=data)
                res = db_obj.session.execute(stmt_ins)
                id = res.inserted_primary_key[0] if res.inserted_primary_key else None  # type: ignore[attr-defined]
            db_obj.session.commit()
        except Exception as e:
            db_obj.session.rollback()
            log.error(e)
            traceback.print_exc()
            return {"code": DB_CODE_ERROR, "msg": 'error ' + str(e)}
        return {"code": DB_CODE_SUCCESS, "msg": "ok", "data": id}

    def get_save(self, id: Optional[int]) -> Dict[str, Any]:
        """
        根据 id 从 t_user_save 表获取用户保存的数据。
        """
        if id is None:
            return {"code": DB_CODE_ERROR, "msg": "id is None"}
        try:
            metadata = MetaData()
            table_obj = Table(TABLE_SAVE, metadata, autoload_with=db_obj.engine)
            stmt = select(table_obj).where(table_obj.c.id == id)
            result = db_obj.session.execute(stmt).fetchone()
            if result:
                # 获取所有列名
                columns = [col.name for col in table_obj.columns]
                data = dict(zip(columns, result))
                # 尝试解析 data 字段的 JSON
                if 'data' in data and isinstance(data['data'], str):
                    try:
                        data['data'] = json.loads(data['data'])
                    except:
                        pass
            else:
                data = {}
        except Exception as e:
            log.error(e)
            traceback.print_exc()
            return {"code": DB_CODE_ERROR, "msg": 'error ' + str(e)}
        return {"code": DB_CODE_SUCCESS, "msg": "ok", "data": data}

    def get_data_idx(self, table: str, id: int, idx: int = 1) -> Dict[str, Any]:
        """根据 id 从指定表获取单个字段的数据。"""
        try:
            metadata = MetaData()
            table_obj = Table(table, metadata, autoload_with=db_obj.engine)
            stmt = select(table_obj).where(table_obj.c.id == id)
            result = db_obj.session.execute(stmt).fetchone()
            if result:
                data = result[idx]
                try:
                    data = json.loads(data)
                except:
                    pass
            else:
                data = "{}"
        except Exception as e:
            log.error(e)
            traceback.print_exc()
            return {"code": DB_CODE_ERROR, "msg": 'error ' + str(e)}
        return {"code": DB_CODE_SUCCESS, "msg": "ok", "data": data}

    def get_data(self, table: str, id: int, fields: Union[str, List[str]]) -> Dict[str, Any]:
        """根据 id 从指定表获取一个或多个字段的数据。"""
        try:
            metadata = MetaData()
            table_obj = Table(table, metadata, autoload_with=db_obj.engine)

            if fields == '*':
                # 返回所有列
                stmt = select(table_obj).where(table_obj.c.id == id)
                result = db_obj.session.execute(stmt).fetchone()
                if result:
                    # 获取所有列名
                    columns = [col.name for col in table_obj.columns]
                    data = dict(zip(columns, result))
                else:
                    data = {}
            else:
                # 指定字段查询
                if isinstance(fields, str):
                    fields = [f.strip() for f in fields.split(',')]
                columns = [table_obj.c[f] for f in fields if f in table_obj.c]
                if not columns:
                    return {"code": DB_CODE_ERROR_RUNTIME, "msg": f"无效的字段: {fields}", "data": None}
                stmt = select(*columns).where(table_obj.c.id == id)
                result = db_obj.session.execute(stmt).fetchone()
                if result:
                    data = dict(zip(fields, result))
                else:
                    data = {}
        except Exception as e:
            log.error(e)
            traceback.print_exc()
            return {"code": DB_CODE_ERROR, "msg": 'error ' + str(e)}
        return {"code": DB_CODE_SUCCESS, "msg": "ok", "data": data}

    def set_data(self, table: str, data: Dict[str, Any], conditions: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        向指定表插入或更新数据。
        如果 data 中包含 id 且存在，则更新；否则插入。
            
        Args:
            table: 表名
            data: 要插入或更新的数据字典
            condition: 可选的更新条件字典，用于实现乐观锁。
                      例如：{"version": 5} 表示只有当 version 字段等于 5 时才更新
                           {"version": {">": 3}} 表示只有当 version > 3 时才更新
        """
        cnt = 0
        try:
            metadata = MetaData()
            table_obj = Table(table, metadata, autoload_with=db_obj.engine)

            # 处理数据：list/dict 转 JSON；DateTime/Date 列把字符串转成 datetime/date
            processed_data = {}
            for key, value in data.items():
                if key in table_obj.c:
                    value = _coerce_sql_value(table_obj.c[key], value)
                if isinstance(value, (list, dict)):
                    processed_data[key] = json.dumps(value, ensure_ascii=False)
                else:
                    processed_data[key] = value

            id = processed_data.get('id')
            if id is not None and id <= 0:
                processed_data.pop('id', None)
                id = None
            if id:
                # 查找是否存在
                stmt_sel = select(table_obj).where(table_obj.c.id == id)
                result = db_obj.session.execute(stmt_sel).fetchone()
                if result:
                    # 存在则更新
                    stmt_upd = table_obj.update().where(table_obj.c.id == id).values(**processed_data)

                    # 添加乐观锁条件
                    if conditions and isinstance(conditions, dict):
                        for k, v in conditions.items():
                            if k not in table_obj.columns:
                                continue
                            col = table_obj.columns[k]
                            if isinstance(v, tuple) and len(v) == 2:
                                op, val = v
                                if op == '>':
                                    stmt_upd = stmt_upd.where(col > val)
                                elif op == '<':
                                    stmt_upd = stmt_upd.where(col < val)
                                elif op == '>=':
                                    stmt_upd = stmt_upd.where(col >= val)
                                elif op == '<=':
                                    stmt_upd = stmt_upd.where(col <= val)
                                elif op == '!=':
                                    stmt_upd = stmt_upd.where(col != val)
                                elif op == 'in':
                                    stmt_upd = stmt_upd.where(col.in_(val))
                                else:
                                    stmt_upd = stmt_upd.where(col == val)
                            else:
                                stmt_upd = stmt_upd.where(col == v)

                    res = db_obj.session.execute(stmt_upd)
                else:
                    # 不存在则插入
                    stmt_ins = table_obj.insert().values(**processed_data)
                    res = db_obj.session.execute(stmt_ins)
                    id = res.inserted_primary_key[0] if res.inserted_primary_key else id  # type: ignore[attr-defined]

            else:
                # 没有 id 直接插入
                stmt_ins = table_obj.insert().values(**processed_data)
                res = db_obj.session.execute(stmt_ins)
                id = res.inserted_primary_key[0] if res.inserted_primary_key else None  # type: ignore[attr-defined]
            db_obj.session.commit()
            cnt = res.rowcount  # type: ignore[attr-defined]
        except Exception as e:
            db_obj.session.rollback()
            log.error(e)
            traceback.print_exc()
            return {"code": DB_CODE_ERROR, "msg": 'error ' + str(e), 'cnt': cnt}
        return {"code": DB_CODE_SUCCESS, "msg": "ok", "data": id, "cnt": cnt}

    def add_score(
        self,
        user_id: int,
        value: int,
        action: str,
        msg: Optional[str],
        out_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """为用户增加或扣除积分，并记录历史。"""
        try:
            # 查找用户
            user = db_obj.session.get(User, user_id)
            if not user:
                return {"code": DB_CODE_ERROR_RUNTIME, "msg": f"用户不存在: {user_id}"}

            # 计算新的积分
            pre_score = user.score
            cur_score = pre_score + int(value)

            # 创建积分历史记录
            score_history = ScoreHistory()
            score_history.user_id = user_id
            score_history.value = value
            score_history.action = action
            score_history.pre_value = pre_score
            score_history.current = cur_score
            score_history.msg = msg if msg else ''
            score_history.dt = fmt_ts()
            score_history.out_key = out_key

            # 更新用户积分
            user.score = cur_score

            # 提交事务
            db_obj.session.add(score_history)
            db_obj.session.commit()

            return {"code": DB_CODE_SUCCESS, "msg": "ok", "data": cur_score}
        except Exception as e:
            db_obj.session.rollback()
            log.error(e)
            traceback.print_exc()
            return {"code": DB_CODE_ERROR, "msg": f'error: {str(e)}'}

    def add_coin(
        self,
        user_id: int,
        value: int,
        action: str,
        msg: Optional[str],
        out_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """为用户增加或扣除金币，并记录历史。"""
        try:
            cur_coin = self.record_coin_change(user_id, int(value), action, msg, out_key)
            db_obj.session.commit()
            return {"code": DB_CODE_SUCCESS, "msg": "ok", "data": cur_coin}
        except ValueError as e:
            db_obj.session.rollback()
            return {"code": DB_CODE_ERROR_RUNTIME, "msg": str(e)}
        except Exception as e:
            db_obj.session.rollback()
            log.error(e)
            traceback.print_exc()
            return {"code": DB_CODE_ERROR, "msg": f'error: {str(e)}'}

    def record_coin_change(self, user_id: int, value: int, action: str, msg: Optional[str],
                           out_key: Optional[str] = None, *, require_balance: bool = False) -> int:
        """更新余额和流水，由调用方提交事务。"""
        session = db_obj.session
        balance = func.coalesce(User.coin, 0)
        change = update(User).where(User.id == user_id)
        if require_balance and value < 0:
            change = change.where(balance >= -value)
        result = session.execute(change.values(coin=balance + value).execution_options(synchronize_session=False))
        current = session.scalar(select(User.coin).where(User.id == user_id))
        if current is None:
            raise ValueError(f'用户不存在: {user_id}')
        if result.rowcount != 1:
            raise ValueError('金币余额不足，无法撤销完成')
        session.add(CoinHistory(user_id=user_id, value=value, action=action, pre_value=current - value,
                                current=current, msg=msg or '', dt=fmt_ts(), out_key=out_key))
        return current

    def del_data(self, table: str, id: int) -> Dict[str, Any]:
        """从指定表删除一条数据。"""
        try:
            # 动态获取表对象
            metadata = MetaData()
            table_obj = Table(table, metadata, autoload_with=db_obj.engine)
            stmt = table_obj.delete().where(table_obj.c.id == id)
            result = db_obj.session.execute(stmt)
            db_obj.session.commit()
            cnt = result.rowcount  # type: ignore[attr-defined]
        except Exception as e:
            db_obj.session.rollback()
            log.error(e)
            traceback.print_exc()
            return {"code": DB_CODE_ERROR, "msg": 'error ' + str(e)}
        return {"code": DB_CODE_SUCCESS, "msg": "ok", "data": cnt}

    def query(self, sql: str) -> Dict[str, Any]:
        """执行原生 SQL 查询。"""
        try:
            result = db_obj.session.execute(text(sql))
            rows = result.fetchall()
            columns = result.keys()
            if rows:
                data = [dict(zip(columns, row)) for row in rows]
            else:
                data = []
        except Exception as e:
            log.error(e)
            traceback.print_exc()
            return {"code": DB_CODE_ERROR, "msg": 'error ' + str(e)}
        return {"code": DB_CODE_SUCCESS, "msg": "ok", "data": data}

    def get_list(self,
                 table: str,
                 page_num: int = 1,
                 page_size: int = 20,
                 fields: Union[str, List[str]] = '*',
                 conditions: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        try:
            # 动态获取表结构
            metadata = MetaData()
            table_obj = Table(table, metadata, autoload_with=db_obj.engine)

            # 构建查询
            if fields == '*' or not isinstance(fields, list):
                query = select(table_obj)
                count_query = select(func.count()).select_from(table_obj)
            else:
                # 字段筛选
                columns = [table_obj.columns[f] for f in fields if f in table_obj.columns]
                if not columns:
                    return {"code": DB_CODE_ERROR, "msg": f"无效的字段: {fields}", "data": None}
                query = select(*columns)
                count_query = select(func.count()).select_from(table_obj)

            # 条件过滤（支持 { field: { ">=": val1, "<=": val2 } } 或 { field: { in: [...] } } 格式）
            if conditions and isinstance(conditions, dict):
                for k, v in conditions.items():
                    if k not in table_obj.columns:
                        continue
                    col = table_obj.columns[k]
                    if isinstance(v, dict):
                        # 支持 { field: { ">=": val1, "<=": val2 } } 或 { field: { in: [...] } } 或 { field: { like: "%val%" } } 格式
                        for op, val in v.items():
                            if op == 'in':
                                query = query.where(col.in_(val))
                                count_query = count_query.where(col.in_(val))
                            elif op == 'like':
                                query = query.where(col.like(val))
                                count_query = count_query.where(col.like(val))
                            elif op == '>=':
                                query = query.where(col >= val)
                                count_query = count_query.where(col >= val)
                            elif op == '<=':
                                query = query.where(col <= val)
                                count_query = count_query.where(col <= val)
                            elif op == '>':
                                query = query.where(col > val)
                                count_query = count_query.where(col > val)
                            elif op == '<':
                                query = query.where(col < val)
                                count_query = count_query.where(col < val)
                            else:
                                query = query.where(col == val)
                                count_query = count_query.where(col == val)
                    else:
                        query = query.where(col == v)
                        count_query = count_query.where(col == v)

            # 获取总数
            total_count = db_obj.session.execute(count_query).scalar() or 0

            # 分页和排序
            query = query.order_by(text('id DESC')).offset((page_num - 1) * page_size).limit(page_size)

            # 执行查询
            result = db_obj.session.execute(query)

            # 转换结果
            if fields == '*' or not isinstance(fields, list):
                # 获取所有列名
                columns = [col.name for col in table_obj.columns]
                data_list = [dict(zip(columns, row)) for row in result]
            else:
                data_list = [dict(zip(fields, row)) for row in result]

            data = {
                'data': data_list,
                'totalCount': total_count,
                'pageNum': page_num,
                'pageSize': page_size,
                'totalPage': (total_count + page_size - 1) // page_size,
            }
            return {"code": DB_CODE_SUCCESS, "msg": "ok", "data": data}
        except Exception as e:
            log.error(e)
            traceback.print_exc()
            return {"code": DB_CODE_ERROR, "msg": f'error: {str(e)}', "data": None}


db_mgr = DbMgr()
