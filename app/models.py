from datetime import datetime

from sqlalchemy import Column, String, Integer, DateTime, Text

from app.extensions import Base



class Config(Base):
    __tablename__ = 'config'

    id = Column('id', Integer, autoincrement=True, primary_key=True)
    name = Column('name', String(20))
    content = Column('content', Text, default='{}')
    create_at = Column('create_at', DateTime, default=datetime.now)
    update_at = Column('update_at', DateTime, default=datetime.now, onupdate=datetime.now)


class Result(Base):
    __tablename__ = 'result'

    id = Column('id', Integer, autoincrement=True, primary_key=True)
    date = Column('date', String(20))
    time = Column('time', String(20))
    tf_flag = Column('tf_flag', String(20))
    valuta = Column('valuta', String(20))
    fsn_count = Column('fsn_count', String(20))
    money_flag = Column('money_flag', String(20))
    ver = Column('ver', String(20))
    undefine = Column('undefine', String(20))
    char_num = Column('char_num', String(20))
    sno = Column('sno', String(200), index=True)
    machine_number = Column('machine_number', String(200))
    reserve1 = Column('reserve1', String(200))
    # image_data 仅为兼容旧数据保留（历史 base64），新记录不再写入，统一置空
    image_data = Column('image_data', Text)
    # 新记录：图像落盘到 IMAGE_STORE_DIR，这里只存文件名，通过 /images/{image_path} 访问
    image_path = Column('image_path', String(100))
    currency_name = Column('currency_name', String(50))
    calc_time = Column('calc_time', DateTime)
    create_at = Column('create_at', DateTime, default=datetime.now, index=True)