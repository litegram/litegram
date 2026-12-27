#############
setMySettings
#############


.. automodule:: litegram.methods.set_my_settings
    :members:
    :member-order: bysource
    :undoc-members: True
    :exclude-members: model_config,model_fields


Usage
=====

.. code-block:: python

    from litegram.enums import CallbackQueryMode

    await bot.set_my_settings(
        supports_inline_queries=True,
        inline_query_placeholder="Search",
        callback_query_mode=CallbackQueryMode.AUTO,
    )

The result is a boolean. Unspecified settings keep their current values.
