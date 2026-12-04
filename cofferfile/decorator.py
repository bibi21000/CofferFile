""" Decorators

From pyramid : https://github.com/Pylons/pyramid/blob/main/src/pyramid/decorator.py

"""
__author__ = 'bibi21000 aka Sébastien GALLET'
__email__ = 'bibi21000@gmail.com'

class reify:
    """Use as a class method decorator.  It operates almost exactly like the
    Python ``@property`` decorator, but it puts the result of the method it
    decorates into the instance dict after the first call, effectively
    replacing the function it decorates with an instance variable.  It is, in
    Python parlance, a non-data descriptor.  The following is an example and
    its usage:

    .. doctest::

        >>> from cofferfile.decorator import reify

        >>> class Foo:
        ...     @reify
        ...     def jammy(self):
        ...         print('jammy called')
        ...         return 1

        >>> f = Foo()
        >>> v = f.jammy
        jammy called
        >>> print(v)
        1
        >>> f.jammy
        1
        >>> # jammy func not called the second time; it replaced itself with 1
        >>> # Note: reassignment is possible
        >>> f.jammy = 2
        >>> f.jammy
        2
    """

    def __init__(self, wrapped):
        # Unwrap classmethod si nécessaire (pour supporter @classmethod @reify_classmethod)
        if isinstance(wrapped, classmethod):
            wrapped = wrapped.__func__
        self.wrapped = wrapped
        self.__name__ = wrapped.__name__
        self.__doc__ = wrapped.__doc__

    def __set_name__(self, owner, name):
        self.__name__ = name

    def __get__(self, inst, objtype=None):
        # Fonctionne aussi bien depuis la classe que depuis une instance
        cls = objtype if objtype is not None else type(inst)
        try:
            val = self.wrapped(cls)
        except Exception:
            log.exception("Exception while reifying %s" % cls)
            raise
        # Stocke sur la classe pour que toutes les instances en bénéficient
        setattr(cls, self.__name__, val)
        return val
