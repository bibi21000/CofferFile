""" Decorators

From pyramid : https://github.com/Pylons/pyramid/blob/main/src/pyramid/decorator.py

"""
__author__ = 'bibi21000 aka Sébastien GALLET'
__email__ = 'bibi21000@gmail.com'

class reify:
    """
    DEPRECATED
    Use as a class method decorator.  It operates almost exactly like the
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
        self.wrapped = wrapped
        self.__name__ = wrapped.__name__
        self.__doc__ = wrapped.__doc__

    def __get__(self, inst, objtype=None):
        if inst is None:
            return self
        val = self.wrapped(inst)
        # reify is a non-data-descriptor which is leveraging the fact
        # that it is not invoked if the equivalent attribute is defined in the
        # object's dict, so the setattr here effectively hides this descriptor
        # from subsequent lookups
        setattr(inst, self.wrapped.__name__, val)
        return val


class reify_class:
    """Variant for class methods.

    .. doctest::
        >>> from cofferfile.decorator import reify_class
        >>> class Foo:
        ...     @reify_reify_class
        ...     def jammy(cls):
        ...         print('jammy called')
        ...         return 1
        >>> Foo.jammy
        jammy called
        1
        >>> Foo.jammy
        1
        >>> # jammy func not called the second time
    """
    def __init__(self, wrapped):
        if isinstance(wrapped, classmethod):
            wrapped = wrapped.__func__
        self.wrapped = wrapped
        self.__name__ = wrapped.__name__
        self.__doc__ = wrapped.__doc__

    def __set_name__(self, owner, name):
        self.__name__ = name

    def __get__(self, inst, objtype=None):
        if objtype is None:
            # Python 3.9 : @classmethod chaining calls __get__(cls, None),
            # inst is then already the class
            objtype = inst if isinstance(inst, type) else type(inst)
        cls = objtype
        val = self.wrapped(cls)
        setattr(cls, self.__name__, val)
        return val
